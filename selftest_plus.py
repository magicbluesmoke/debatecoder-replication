"""Self-test the HumanEval+ grader: the official canonical solution must pass its own plus tests.

If this is not 164/164, the instrument is wrong and its numbers mean nothing.
"""
import os
import sys
import subprocess
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import harness           # noqa: E402
import plus_grader       # noqa: E402

harness.TIMEOUT_EXEC = 30
plus = plus_grader.load_plus()
fails = []
t0 = time.time()
for tid, rec in sorted(plus.items(), key=lambda kv: int(kv[0].split("/")[1])):
    try:
        block = plus_grader.make_test_block(rec)
    except Exception as e:
        fails.append((tid, "BUILD: %s" % e))
        continue
    prog = rec["prompt"] + rec["canonical_solution"] + "\n" + block + "\n"
    ok, log = harness.run_program(prog)
    if not ok:
        fails.append((tid, log[-300:]))
    print("%-14s %s" % (tid, "ok" if ok else "FAIL"), flush=True)

print("\n%d/%d passed in %.1fs" % (len(plus) - len(fails), len(plus), time.time() - t0))
for tid, msg in fails[:10]:
    print("FAIL", tid, "|", msg.replace("\n", " | ")[:300])
