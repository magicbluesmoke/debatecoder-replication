"""Analysis for the local DebateCoder replication. Prints plain text, saves markdown."""
import json
import math
import os
import sys
from itertools import product

BASE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(BASE, "results")
MODEL = os.environ.get("DC_MODEL", "aux-text")


def load(prefix):
    p = os.path.join(RES, prefix)
    out = {}
    if not os.path.exists(p):
        return out
    for line in open(p):
        try:
            r = json.loads(line)
        except Exception:
            continue
        out[r["task_id"]] = r
    return out


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p, max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact(b, c):
    """b: only arm2 passed; c: only arm1 passed."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def auc(scores, labels):
    """AUC that higher score -> label 1, via Mann-Whitney U."""
    pairs = [(s, y) for s, y in zip(scores, labels) if s is not None]
    pos = [s for s, y in pairs if y == 1]
    neg = [s for s, y in pairs if y == 0]
    if not pos or not neg:
        return None
    wins = 0.0
    for a in pos:
        for b in neg:
            wins += 1.0 if a > b else (0.5 if a == b else 0.0)
    return wins / (len(pos) * len(neg))


def main():
    ARMS = ("direct", "debug_raw", "debug_review", "debug_placebo")
    arms = {a: load("e1-%s-%s.jsonl" % (a, MODEL)) for a in ARMS}
    common = set(arms["direct"])
    for a in arms:
        common &= set(arms[a])
    common = sorted(common, key=lambda t: int(t.split("/")[1]))
    lines = []

    def p(s=""):
        print(s)
        lines.append(s)

    p("MODEL: %s    tasks in common across all three arms: %d" % (MODEL, len(common)))
    p("")
    p("E1 - PASS@1 (greedy, official HumanEval grader, sandboxed execution)")
    p("%-14s %6s %-22s %8s %8s %10s %12s" % ("arm", "pass", "95% CI (Wilson)", "calls", "prompt_k", "compl_k", "s/task"))
    for a in ARMS:
        rs = [arms[a][t] for t in common]
        k = sum(r["passed"] for r in rs)
        pp, lo, hi = wilson(k, len(rs))
        calls = sum(r["api_calls"] for r in rs) / len(rs)
        pt = sum(r["prompt_tokens"] for r in rs) / 1000 / len(rs)
        ct = sum(r["completion_tokens"] for r in rs) / 1000 / len(rs)
        lat = sum(r["latency_s"] for r in rs) / len(rs)
        p("%-14s %6.2f%% [%.2f%%, %.2f%%]      %6.2f %8.2f %10.2f %12.1f"
          % (a, 100 * pp, 100 * lo, 100 * hi, calls, pt, ct, lat))
    p("")

    p("E1 - PAIRED CONTRASTS (McNemar exact, two-sided)")
    def contrast(a1, a2, label):
        b = sum(1 for t in common if arms[a2][t]["passed"] and not arms[a1][t]["passed"])
        c = sum(1 for t in common if arms[a1][t]["passed"] and not arms[a2][t]["passed"])
        pv = mcnemar_exact(b, c)
        p("  %-34s +%d fixed, -%d broken, net %+d, p=%.4f" % (label, b, c, b - c, pv))
        return pv
    contrast("direct", "debug_raw", "direct -> debug_raw (raw log)")
    contrast("direct", "debug_review", "direct -> debug_review")
    contrast("debug_raw", "debug_placebo", "debug_raw -> debug_placebo (extra call, no text)")
    contrast("debug_placebo", "debug_review", "debug_placebo -> debug_review (KEY: content)")
    contrast("debug_raw", "debug_review", "debug_raw -> debug_review")
    p("")

    # repair economics
    p("E1 - REPAIR ECONOMICS")
    d_fail = [t for t in common if not arms["direct"][t]["passed"]]
    p("  tasks the direct arm failed: %d" % len(d_fail))
    for a in ("debug_raw", "debug_placebo", "debug_review"):
        fixed = sum(1 for t in d_fail if arms[a][t]["passed"])
        rounds = [arms[a][t]["repair_rounds"] for t in common if arms[a][t]["repair_rounds"] > 0]
        avg_rounds = sum(rounds) / len(rounds) if rounds else 0
        extra_calls = sum(arms[a][t]["api_calls"] - 1 for t in common)
        p("  %-13s recovered %d/%d (%.1f%% of failures), %.2f avg repair rounds, %d extra calls"
          % (a, fixed, len(d_fail), 100 * fixed / max(1, len(d_fail)), avg_rounds, extra_calls))
    for a in ("direct", "debug_placebo", "debug_review"):
        tot = sum(arms[a][t]["prompt_tokens"] + arms[a][t]["completion_tokens"] for t in common)
        k = sum(arms[a][t]["passed"] for t in common)
        if k:
            p("  %-13s tokens per SOLVED task: %.1fk" % (a, tot / k / 1000))
    p("")

    # E2
    conf = load("e2-confidence-%s.jsonl" % MODEL)
    if conf:
        gated = [t for t in common if conf.get(t, {}).get("gamma") is not None]
        gammas = [conf[t]["gamma"] for t in gated]
        y = [1 if arms["direct"][t]["passed"] else 0 for t in gated]
        p("E2 - CONFIDENCE GATING PREMISE (Gamma = mean of 3 persona confidences, tau = 95)")
        p("  n = %d, Gamma range [%.1f, %.1f], mean %.1f, median %.1f"
          % (len(gated), min(gammas), max(gammas), sum(gammas) / len(gammas),
             sorted(gammas)[len(gammas) // 2]))
        for tau in (95, 90, 85, 80):
            fire = [t for t in gated if conf[t]["gamma"] >= tau]
            rest = [t for t in gated if conf[t]["gamma"] < tau]
            fp = sum(1 for t in fire if arms["direct"][t]["passed"])
            rp = sum(1 for t in rest if arms["direct"][t]["passed"])
            p("  tau=%2d -> gate fires on %3d/%3d (%.1f%%) | pass when gated %s | pass when not %s"
              % (tau, len(fire), len(gated), 100 * len(fire) / len(gated),
                 ("%.1f%%" % (100 * fp / len(fire))) if fire else "n/a",
                 ("%.1f%%" % (100 * rp / len(rest))) if rest else "n/a"))
        a = auc(gammas, y)
        p("  AUC of Gamma predicting actual pass: %s  (0.5 = no signal)"
          % ("n/a" if a is None else "%.3f" % a))
        parsed = sum(1 for t in gated if conf[t]["n_parsed"] == 3)
        p("  well-formed JSON from all 3 agents: %d/%d (%.1f%%)" % (parsed, len(gated), 100 * parsed / len(gated)))
        spread = [max(x["confidence"] for x in conf[t]["agents"] if x["confidence"] is not None)
                  - min(x["confidence"] for x in conf[t]["agents"] if x["confidence"] is not None)
                  for t in gated if conf[t]["n_parsed"] == 3]
        if spread:
            p("  intra-task spread across the 3 personas: mean %.1f pts, median %.1f pts"
              % (sum(spread) / len(spread), sorted(spread)[len(spread) // 2]))
        p("")

    out = os.path.join(BASE, "results", "report-%s.md" % MODEL)
    open(out, "w").write("\n".join(lines) + "\n")
    print("\nsaved:", out)


if __name__ == "__main__":
    main()
