# Local replication: "Adaptive Confidence Gating in Multi-Agent Collaboration" (arXiv 2601.21469v1)

Reproduced locally 2026-11-20. Model: Qwen3.5-4B q4_k_m (`aux-text` on llama.cpp :8082), greedy,
official HumanEval prompts, official grader logic, execution inside bwrap (`--unshare-all`, read-only
system, disposable cwd, 10-30 s limit). 164/164 problems, all arms paired by task_id.

Two claims were tested. The full 3-round debate + Synthesizer stage was NOT reproduced.

## Instrument validation (before any result was trusted)

- Baseline grader: correct solution passes, deliberately wrong solution fails.
- Strict grader (HumanEval+ differential testing against canonical solutions):
  - official canonical solution on its own plus-tests: 164/164 pass (25 s)
  - known-wrong candidate (HumanEval/26): fails with the exact diverging input
  - plus pass rate is always <= base pass rate for the same code (74.4% vs 79.3% for `direct`)

## E1 - Does a Code-Reviewer diagnosis before the Debugging Agent help?

Arms differ only after the first failure. `debug_review` = Reviewer call produced a cause analysis +
fix plan, handed to the Debugger. `debug_placebo` = identical extra Reviewer call, its text discarded
(length/compute-matched control). `debug_raw` = raw test log to the Debugger (MapCoder style).

### Base HumanEval tests

| arm | pass@1 | 95% CI | calls/task | tokens/solved | s/task |
|---|---|---|---|---|---|
| direct | 79.27% | 72.43-84.77 | 1.00 | 0.4k | 3.0 |
| debug_raw | 79.27% | 72.43-84.77 | 1.42 | 0.9k | 5.4 |
| debug_placebo | 78.66% | 71.77-84.24 | 1.85 | 1.3k | 7.4 |
| debug_review | 89.02% | 83.32-92.94 | 1.73 | 1.2k | 9.1 |

Paired McNemar (exact, two-sided), n=164:
- direct -> debug_raw: +2 fixed / -2 broken, net 0, p=1.0000
- debug_raw -> debug_placebo: +1 / -2, net -1, p=1.0000  (extra call alone: nothing)
- debug_placebo -> debug_review: +19 / -2, net +17, p=0.0002  (content of the diagnosis)
- direct -> debug_review: +17 / -1, net +16, p=0.0001

Of the 34 tasks `direct` failed, recovered: debug_raw 2, debug_placebo 2, debug_review 17 (50%).

### HumanEval+ strict tests (repair loop graded by strict tests, so failures are real edge cases)

| arm | pass@1 | 95% CI | calls/task |
|---|---|---|---|
| direct | 73.78% | 66.56-79.91 | 1.00 |
| debug_raw | 75.61% | 68.50-81.55 | 1.50 |
| debug_review | 85.37% | 79.15-89.96 | 1.87 |

- direct -> debug_raw: +3 / -0, p=0.2500 (not significant)
- debug_raw -> debug_review: +16 / -0, p<0.0001
- direct -> debug_review: +19 / -0, p<0.0001
- of 43 direct failures: debug_raw recovered 3, debug_review recovered 19 (44%)

Conclusion E1: the reviewer-before-debugger split reproduces, and it reproduces because of the
diagnosis content, not the extra call. The effect survives transfer to strict tests, where the
reviewed arm never broke a previously passing task.

## E2 - Is the confidence gate real?

Same 164 problems, three persona prompts (User/Technical/QA) asked for a plan + integer confidence.
Gamma = mean of the three. Paper's threshold: fire (skip debate) when Gamma >= 95.

- Gamma: min 60.0, max 100.0, mean 98.0, median 98.3
- distinct values emitted per persona across 164 tasks: user 3, technical 3, qa 5
- intra-task spread across personas: mean 4.6 points; identical on 50/164 tasks
- gate fires on 157/164 = 95.7% of tasks at tau=95
- pass rate of gated tasks 79.6% vs non-gated 71.4% (n=7)
- AUC of Gamma predicting actual pass: 0.614
- at tau=100 the split is 89.8% vs 74.8% (30% of tasks gated) - signal exists only at the extreme,
  and 100 is not the paper's threshold

Conclusion E2: at tau=95 the gate is effectively always open. It cannot produce the claimed 35%
call reduction; the confidence score is a near-constant scalar with weak discriminative power.

## What this does and does not say about the paper

Supported: reviewer-guided debugging beats raw-log debugging by a wide margin, with the same call
budget (+9.8 points on base tests, +11.6 on strict tests, p<0.0001). This is the paper's ablation
direction (61.59 -> 67.07) and it is much larger here.

Not supported: the gating mechanism as specified. The efficiency claim rests on a signal that does
not vary.

Not tested: 3-round debate, fusion, the 70.12% headline (no prompt text published, different model).

## Limitations

- one model, greedy decoding, one run per task for every arm reported here: no sampling variance estimate
  (three temperature-0.7 repeats of `direct` exist in `results/e1-direct-aux-textt07s{1,2,3}.jsonl`:
  71.3 / 72.6 / 70.1%, spread 2.4 points; greedy `direct` at 79.3% sits ~10 standard errors above that
  mean, so greedy decoding is not a draw from the sampling distribution and these conclusions apply to
  greedy only)
- greedy decoding was not bit-reproducible on this server: 6 of 164 `direct` generations differ between
  two runs with identical prompts, tokens and settings (llama.cpp batching), so the post-hoc regrade
  (`results/regradeplus-*.jsonl`) lands within one or two tasks of the `e1plus-*` table. Grader verdicts
  on identical code are deterministic; the code itself is not.
- single benchmark family (164 problems); 43-34 failures bounds the resolution of the paired test
- my reviewer/debugger prompts, not the paper's (unpublished) ones; absolute numbers are not comparable
- the 4B model is far stronger than the paper's 1B, so repair headroom is smaller here than in the paper
- E2 persona prompts are my reconstruction; still, 3 distinct values in 164 tasks is degenerate

## Artifacts

- `harness.py` prompt/arm/grader definitions, `run.py` resumable base runner, `e1plus_run.py` strict runner
- `plus_grader.py` HumanEval+ differential grader, `selftest_plus.py` instrument self-test
- `confidence.py` E2, `analyze.py` statistics (Wilson CI, exact McNemar, AUC)
- `results/regradeplus-*.jsonl` are derived from `results/e1-*.jsonl` by `regrade_plus.py`; they differ
  slightly from the `e1plus-*` table because greedy generation is not bit-reproducible on this server
  (see Limitations)
- `results/e1-*.jsonl`, `results/e1plus-*.jsonl`, `results/e2-confidence-*.jsonl` raw per-task records
