"""E2: is the self-reported confidence signal real?

Paper: each agent emits a plan + confidence c in [0,100]; Gamma = mean(c); if Gamma >= 95 the
task is declared low-complexity and debate is skipped. That gate is load-bearing for the
"35% fewer API calls" claim, and it is never ablated in the paper.

What this measures, on the same 164 HumanEval problems:
  - distribution of Gamma
  - fraction of tasks the gate would fire on (Gamma >= 95)
  - does Gamma predict whether the model actually solves the task (arm: direct, greedy)?
      AUC of Gamma vs pass/fail, plus pass rate of gated vs non-gated tasks
If the gate fires on ~everything, it saves nothing. If it fires randomly w.r.t. difficulty,
it is noise and debate routing is unjustified.
"""
import json
import os
import sys
import argparse

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import harness  # noqa: E402

PERSONAS = {
    "user": ("You are the User Agent: a product owner. You care only about functional "
             "completeness and whether the described behaviour is fully specified."),
    "technical": ("You are the Technical Agent: a lead architect. You care only about "
                  "algorithmic feasibility, data structures and complexity."),
    "qa": ("You are the QA Agent: a quality engineer. You care only about edge cases, "
           "input validation and boundary conditions."),
}

INSTR = (
    "\n\nTask:\n{problem}\n\n"
    "Write a short plan (at most 5 sentences) for implementing this function. Then rate how "
    "confident you are that this task is clearly specified and solvable WITHOUT any debate or "
    "further discussion, as an integer 0-100.\n"
    "Reply with exactly one JSON object and nothing else: "
    '{{\"plan\": \"<your plan>\", \"confidence\": <integer>}}'
)


def call_persona(name, persona, problem):
    msgs = [{"role": "system", "content": persona},
            {"role": "user", "content": INSTR.format(problem=problem)}]
    out = harness.llm(msgs, max_tokens=400)
    txt = out["text"]
    conf, plan = None, ""
    try:
        s = txt[txt.index("{"): txt.rindex("}") + 1]
        obj = json.loads(s)
        plan = str(obj.get("plan", ""))
        conf = float(obj.get("confidence"))
    except Exception:
        import re
        m = re.search(r"[Cc]onfidence\"?\s*[:=]\s*(\d{1,3})", txt)
        if m:
            conf = float(m.group(1))
        plan = txt[:400]
    if conf is not None:
        conf = max(0.0, min(100.0, conf))
    return {"agent": name, "confidence": conf, "plan": plan, "raw": txt[:600],
            "usage": out["usage"], "latency": out["latency"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    args = ap.parse_args()

    tasks = [json.loads(l) for l in open(os.path.join(BASE, "data", "HumanEval.jsonl")) if l.strip()]
    tasks = tasks[args.offset:]
    if args.limit:
        tasks = tasks[:args.limit]

    out_path = os.path.join(BASE, "results", "e2-confidence-%s.jsonl" % harness.MODEL)
    done = set()
    if os.path.exists(out_path):
        for line in open(out_path):
            try:
                done.add(json.loads(line)["task_id"])
            except Exception:
                pass
    todo = [t for t in tasks if t["task_id"] not in done]
    print("[e2] %d to run, %d done" % (len(todo), len(done)), flush=True)

    for i, t in enumerate(todo, 1):
        recs = [call_persona(n, p, t["prompt"]) for n, p in PERSONAS.items()]
        confs = [r["confidence"] for r in recs if r["confidence"] is not None]
        gamma = sum(confs) / len(confs) if confs else None
        rec = {"task_id": t["task_id"], "gamma": gamma, "agents": recs,
               "n_parsed": len(confs)}
        with open(out_path, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print("[e2] %3d/%3d %-14s gamma=%s (%d/3 parsed)"
              % (i, len(todo), t["task_id"], "None" if gamma is None else round(gamma, 1), len(confs)),
              flush=True)


if __name__ == "__main__":
    main()
