"""Regrade the stored final code of every arm under HumanEval+ (strict) tests.

No new generation: this measures whether repair driven by the base test log/bug-report also
fixes the behaviours the base tests never check.
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import harness      # noqa: E402
import plus_grader  # noqa: E402

MODEL = os.environ.get("DC_MODEL", "aux-text")
harness.TIMEOUT_EXEC = 30
plus = plus_grader.load_plus()

for arm in ("direct", "debug_raw", "debug_review"):
    src = os.path.join(BASE, "results", "e1-%s-%s.jsonl" % (arm, MODEL))
    if not os.path.exists(src):
        continue
    out = os.path.join(BASE, "results", "regradeplus-%s-%s.jsonl" % (arm, MODEL))
    recs = []
    for line in open(src):
        line = line.strip()
        if not line:
            continue
        try:
            recs.append(json.loads(line))
        except Exception:
            # partial trailing line from an in-flight run
            continue
    written = 0
    with open(out, "w") as f:
        for r in recs:
            tid = r["task_id"]
            rec = plus[tid]
            prog = rec["prompt"] + r["final_code"] + "\n" + plus_grader.make_test_block(rec) + "\n"
            ok, log = harness.run_program(prog)
            f.write(json.dumps({
                "task_id": tid, "arm": arm, "passed_plus": ok,
                "passed_base": r["passed"], "repair_rounds": r["repair_rounds"],
                "final_log_plus": log[-800:],
            }) + "\n")
            written += 1
    k = sum(1 for l in open(out) if json.loads(l)["passed_plus"])
    print("%-13s base-stored %d/%d -> plus %d/%d (%.1f%%)"
          % (arm, sum(r["passed"] for r in recs), len(recs), k, written, 100 * k / written))
