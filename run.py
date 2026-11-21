"""Resumable runner. Appends one JSON line per (arm, task). Re-running skips completed work."""
import argparse
import json
import os
import sys
import time
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import harness  # noqa: E402


def load_tasks(limit=None, offset=0):
    tasks = []
    with open(os.path.join(BASE, "data", "HumanEval.jsonl")) as f:
        for line in f:
            if line.strip():
                tasks.append(json.loads(line))
    tasks = tasks[offset:]
    return tasks[:limit] if limit else tasks


def done_keys(path):
    keys = set()
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    rec = json.loads(line)
                    keys.add(rec["task_id"])
                except Exception:
                    continue
    return keys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["direct", "debug_raw", "debug_review", "debug_placebo"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--tag", default="")
    args = ap.parse_args()

    model = harness.MODEL
    out = os.path.join(BASE, "results", "e1-%s-%s%s.jsonl" % (args.arm, model, args.tag))
    finished = done_keys(out)
    tasks = load_tasks(args.limit or None, args.offset)
    todo = [t for t in tasks if t["task_id"] not in finished]
    print("[%s] %d tasks, %d already done, %d to run" % (args.arm, len(tasks), len(finished), len(todo)), flush=True)

    t_start = time.time()
    n_pass = 0
    for i, task in enumerate(todo, 1):
        t0 = time.time()
        try:
            rec = harness.evaluate(task, args.arm)
        except Exception as e:
            print("[%s] FAIL %s: %s" % (args.arm, task["task_id"], e), flush=True)
            traceback.print_exc()
            continue
        with open(out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        n_pass += rec["passed"]
        el = time.time() - t_start
        eta = el / i * (len(todo) - i) / 60
        print("[%s] %3d/%3d %-14s pass=%-5s calls=%d %5.1fs  (running pass %d/%d, eta %.1f min)"
              % (args.arm, i, len(todo), task["task_id"], rec["passed"], rec["api_calls"],
                 time.time() - t0, n_pass, i, eta), flush=True)
    print("[%s] done. %d/%d passed this run." % (args.arm, n_pass, len(todo)), flush=True)


if __name__ == "__main__":
    main()
