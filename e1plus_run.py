"""E1+ : same three arms, same prompts, but graded by HumanEval+ strict differential tests.

The repair loop therefore sees genuine strict failures (edge cases the base tests never touch),
which is where a reviewer's cause analysis should actually pay off.
Output files: results/e1plus-A-<arm>-<model>.jsonl  (arm in filename after "plus-")
"""
import json
import os
import sys
import time
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import harness      # noqa: E402
import plus_grader  # noqa: E402

harness.TIMEOUT_EXEC = 30
_plus = plus_grader.load_plus()
_blocks = {tid: plus_grader.make_test_block(rec) for tid, rec in _plus.items()}


def grade_strict(task, code):
    prog = task["prompt"] + code + "\n" + _blocks[task["task_id"]] + "\n"
    return harness.run_program(prog)


harness.grade = grade_strict


def main():
    arm = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    tasks = []
    for tid, rec in sorted(_plus.items(), key=lambda kv: int(kv[0].split("/")[1])):
        tasks.append({"task_id": tid, "prompt": rec["prompt"], "test": rec["test"],
                      "entry_point": rec["entry_point"]})
    if limit:
        tasks = tasks[:limit]

    out = os.path.join(BASE, "results", "e1plus-%s-%s.jsonl" % (arm, harness.MODEL))
    done = set()
    if os.path.exists(out):
        for line in open(out):
            try:
                done.add(json.loads(line)["task_id"])
            except Exception:
                pass
    todo = [t for t in tasks if t["task_id"] not in done]
    print("[plus:%s] %d to run, %d done" % (arm, len(todo), len(done)), flush=True)

    n_pass = 0
    t0 = time.time()
    for i, task in enumerate(todo, 1):
        try:
            rec = harness.evaluate(task, arm)
        except Exception as e:
            print("FAIL", task["task_id"], e, flush=True)
            traceback.print_exc()
            continue
        with open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        n_pass += rec["passed"]
        print("[plus:%s] %3d/%3d %-14s pass=%-5s calls=%d %5.1fs (run pass %d/%d, eta %.0f min)"
              % (arm, i, len(todo), task["task_id"], rec["passed"], rec["api_calls"],
                 rec["latency_s"], n_pass, i, (time.time() - t0) / i * (len(todo) - i) / 60), flush=True)
    print("[plus:%s] done. %d/%d" % (arm, n_pass, len(todo)), flush=True)


if __name__ == "__main__":
    main()
