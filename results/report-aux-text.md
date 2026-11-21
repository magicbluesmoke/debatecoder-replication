MODEL: aux-text    tasks in common across all three arms: 164

E1 - PASS@1 (greedy, official HumanEval grader, sandboxed execution)
arm              pass 95% CI (Wilson)           calls prompt_k    compl_k       s/task
direct          79.27% [72.43%, 84.77%]        1.00     0.20       0.15          3.0
debug_raw       79.27% [72.43%, 84.77%]        1.42     0.72       0.26          5.4
debug_review    89.02% [83.32%, 92.94%]        1.73     0.73       0.36          9.1
debug_placebo   78.66% [71.77%, 84.24%]        1.85     0.60       0.39          7.4

E1 - PAIRED CONTRASTS (McNemar exact, two-sided)
  direct -> debug_raw (raw log)      +2 fixed, -2 broken, net +0, p=1.0000
  direct -> debug_review             +17 fixed, -1 broken, net +16, p=0.0001
  debug_raw -> debug_placebo (extra call, no text) +1 fixed, -2 broken, net -1, p=1.0000
  debug_placebo -> debug_review (KEY: content) +19 fixed, -2 broken, net +17, p=0.0002
  debug_raw -> debug_review          +17 fixed, -1 broken, net +16, p=0.0001

E1 - REPAIR ECONOMICS
  tasks the direct arm failed: 34
  debug_raw     recovered 2/34 (5.9% of failures), 1.97 avg repair rounds, 69 extra calls
  debug_placebo recovered 2/34 (5.9% of failures), 2.00 avg repair rounds, 140 extra calls
  debug_review  recovered 17/34 (50.0% of failures), 1.67 avg repair rounds, 120 extra calls
  direct        tokens per SOLVED task: 0.4k
  debug_placebo tokens per SOLVED task: 1.3k
  debug_review  tokens per SOLVED task: 1.2k

E2 - CONFIDENCE GATING PREMISE (Gamma = mean of 3 persona confidences, tau = 95)
  n = 164, Gamma range [60.0, 100.0], mean 98.0, median 98.3
  tau=95 -> gate fires on 157/164 (95.7%) | pass when gated 79.6% | pass when not 71.4%
  tau=90 -> gate fires on 160/164 (97.6%) | pass when gated 79.4% | pass when not 75.0%
  tau=85 -> gate fires on 162/164 (98.8%) | pass when gated 79.0% | pass when not 100.0%
  tau=80 -> gate fires on 162/164 (98.8%) | pass when gated 79.0% | pass when not 100.0%
  AUC of Gamma predicting actual pass: 0.614  (0.5 = no signal)
  well-formed JSON from all 3 agents: 164/164 (100.0%)
  intra-task spread across the 3 personas: mean 4.6 pts, median 5.0 pts

