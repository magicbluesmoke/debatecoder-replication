# debatecoder-replication

Local replication of the E1 and E2 claims in *Adaptive Confidence Gating in
Multi-Agent Collaboration for Efficient and Optimized Code Generation*
([arXiv 2601.21469v1](https://arxiv.org/abs/2601.21469)). Runs on HumanEval
(164 problems) against a local model served by llama.cpp.

**Result in one line:** the reviewer-before-debugger split reproduces and is
driven by the diagnosis content, not by the extra model call; the confidence
gate as specified does not (the score is near-constant, so the gate is open on
95.7% of tasks). Read [REPORT.md](REPORT.md) for the numbers, the paired
McNemar tests and the limitations.

## What is measured

| E1 | Does a Code-Reviewer diagnosis before the Debugging Agent beat a raw test log? Arms: `direct`, `debug_raw`, `debug_placebo` (length/compute-matched control), `debug_review`. |
|---|---|
| E2 | Is the self-reported confidence signal real? Three personas emit a plan + confidence in [0,100]; Gamma = mean; the paper's gate fires at Gamma >= 95. |

The 3-round debate and synthesizer stages are **not** reproduced.

## Requirements

- Python 3.10+ — the harness is **stdlib only**, there is nothing to pip install.
- `bwrap` (bubblewrap). Model-generated code is executed with `--unshare-all`,
  a read-only system and a disposable cwd.
- An OpenAI-compatible chat-completions endpoint. Default
  `http://127.0.0.1:8082/v1/chat/completions` (llama.cpp) with model `aux-text`.
  Override with `DC_ENDPOINT`, `DC_MODEL`, `DC_TEMP` (default temperature 0).

## Reproduce

Everything is relative to the repository root; no absolute paths are baked in.

```sh
# 1. instrument self-test: official canonical solutions must pass their own
#    plus-tests, a known-wrong candidate must fail
python3 selftest_plus.py

# 2. E1, base HumanEval grader (resumable: re-running skips finished task_ids)
python3 run.py --arm direct
python3 run.py --arm debug_raw
python3 run.py --arm debug_placebo
python3 run.py --arm debug_review

# 3. E1, strict HumanEval+ grader as the repair-loop signal
python3 e1plus_run.py direct
python3 e1plus_run.py debug_raw
python3 e1plus_run.py debug_review

# 4. E2 confidence gate
python3 confidence.py

# 5. statistics: Wilson CIs, exact McNemar, AUC -> results/report-<model>.md
python3 analyze.py

# (optional) re-grade the stored base-arm code with the strict grader; no model calls
python3 regrade_plus.py
```

`analyze.py` reads `results/*.jsonl` and writes `results/report-<model>.md`.
`logs/` is created on demand and gitignored.

Run time is roughly 3 s/task for `direct` and 9 s/task for `debug_review` on a
4B q4_k_m model, so the full E1 base sweep is about 25 minutes.

## Data

`data/HumanEval.jsonl` (OpenAI, MIT) and `data/heplus.jsonl` (EvalPlus,
Apache-2.0) are redistributed so the numbers can be recomputed offline. They are
third-party material under their own licenses — see [THIRD_PARTY.md](THIRD_PARTY.md).

## Files

- `harness.py` — model call, arm prompts, truncation rules, bwrap grader
- `run.py` — resumable base-test runner over the four E1 arms
- `e1plus_run.py` — same loop, strict HumanEval+ grading
- `plus_grader.py` — differential HumanEval+ grader
- `selftest_plus.py` — instrument self-test
- `confidence.py` — E2 persona sweep
- `analyze.py` — statistics and report generation
- `regrade_plus.py` — re-grade an existing `results/e1-*.jsonl` with the strict grader

## Notes on the raw records

`results/*.jsonl` hold one record per task per arm. In the committed copies the
local absolute path in the captured `final_log` strings has been replaced with
`<REPO>`; no measured field (code, tokens, passed, timings) was altered.

## License

Code: MIT, see [LICENSE](LICENSE). Data: see [THIRD_PARTY.md](THIRD_PARTY.md).
