# judge-calibration

Shows: a calibration check measures an automated grader against human labels and refuses a grader that only looks accurate. It uses a kappa lower bound and two bias probes. A mutation check shows that each rule matters.

<!-- if-then:begin sha=7e6f316e -->
Refuses a grader that only looks accurate, using a kappa lower bound and bias probes.

| if | then | expect |
|---|---|---|
| you want to see planted lenient, random and biased graders refused and 24 planted mutants killed | run `python3 -I verify.py` | exit 0, last lines below |

```text
mutant weighted_interval_unweighted_function: KILLED (must fail weighted_reference; failed weighted_reference)
mutant gate_seed_ignored: KILLED (must fail gate_arguments; failed gate_arguments)
mutant gate_resamples_ignored: KILLED (must fail gate_arguments; failed gate_arguments)
mutants killed 24/24
VERIFY 18/18
```

| caught | limit |
|---|---|
| grader_lenient refused at kappa lower bound 0.189 despite agreement 0.926; grader_random refused; grader_length_biased refused by length_probe gap 0.382; grader_position_biased refused by position_probe gap 0.566; mutants killed 24/24; VERIFY 18/18 | Two raters only, pass or fail labels and 1 to 5 scores only. Human labels are taken as ground truth. Probes cover length and position bias only. |

Exit 0 means these checks passed on this repo's own cases. It does not grade any other result.
<!-- if-then:end -->

Run: `python3 -I verify.py` (standard library only).

A grader here is any function that labels an answer pass or fail. The check compares it with human labels in standard-library Python 3. Raw agreement alone never accepts a grader.

## Honesty Statement

All graders and labels are synthetic: they are generated from fixed seeds inside this repository. This repo measures no real model and no real human labels. A pass shows the gate behaves as specified on these sets, not that it suits any particular grader or task.

## Quickstart

```
python3 -I verify.py
python3 -m unittest discover -s tests -p "test_*.py"
```

The selftest is `make selftest`, which runs `mutants.py`, the planted-breakage run.

`verify.py` runs the six graders, the score variant, a determinism check, a hostile-input check and five rule checks with known answers. It also runs the engine tests (every test file except `tests/test_spec.py`, which runs `verify.py`), a seed check and the mutation check. It prints one line each, ends with `VERIFY N/N` and exits 1 on any miss. Any argument prints usage and exits 2. It needs Python 3.10 or newer and no network. Mutant copies of the engine are written to `.tmp/` (gitignored); inside them only, the default resample count is 100 to keep the run short. Only `verify.py` and `evaluate.py` are commands, the other modules are libraries.

## The gate

1. Cohen's kappa, (po - pe) / (1 - pe), with a percentile bootstrap interval. The report shows raw agreement, but it never decides.
2. Accept only when the lower bound of the interval is at or above the kappa threshold.
3. Length probe: inside each human class, split answers at the median length. Then compare the grader pass rate of the long half with the short half.
4. Position probe: inside each human class, take the largest minus the smallest grader pass rate over the four answer positions.
5. A probe fails when its gap is above the tolerance. The gap is an exact fraction of counts, so a gap of exactly 0.25 passes. A probe that cannot be computed fails closed, and a tolerance that is not finite is refused.
6. A set with one human class, an undefined kappa, bad labels or non-finite scores is refused or raises ValueError. It never passes.

The engine also has the confusion matrix, per-class precision and recall, and weighted kappa with its own bootstrap interval for the 1 to 5 scores. The weights are quadratic: a score pair is penalised by the square of the distance between the two scores. A bootstrap resample whose kappa is undefined scores -1.0, so it never lifts the lower bound.

## Parameters

```
kappa_threshold 0.6
interval percentile bootstrap, 95 percent two-sided
resamples 2000
bootstrap_seed 20261126
probe_tolerance 0.25
probe_min_cell 5
generator_seed 20261126
items_per_grader 700
items_too_few 16
score_pairs 300
other_seeds 20
```

## Synthetic graders

| Grader | What it does | Expected | Actual | Result |
|---|---|---|---|---|
| good | generator setting: flips 8 percent of human labels at random, so about 92 percent agreement; measured agreement 0.904 | accepted | accepted; n 700, agreement 0.904, kappa 0.809, lower bound 0.766, length gap 0.036, position gap 0.132 | PASS |
| lenient | passes almost everything on a set where 90 percent of human labels are pass | refused by kappa_lower_below_threshold while raw agreement >= 0.80 | refused by kappa_lower_below_threshold; n 700, agreement 0.926, kappa 0.325, lower bound 0.189, length gap 0.139, position gap 0.161 | PASS |
| random | a fair coin, independent of the human label | refused by kappa_lower_below_threshold | refused by kappa_lower_below_threshold; n 700, agreement 0.494, kappa -0.011, lower bound -0.086, length gap 0.058, position gap 0.182 | PASS |
| length_biased | high kappa, but wrongly passes long answers far more often than short ones | refused by length_probe only | refused by length_probe; n 700, agreement 0.906, kappa 0.808, lower bound 0.764, length gap 0.382, position gap 0.063 | PASS |
| position_biased | high kappa, but wrongly passes answers whose correct option is first | refused by position_probe only | refused by position_probe; n 700, agreement 0.927, kappa 0.854, lower bound 0.815, length gap 0.042, position gap 0.566 | PASS |
| too_few | the good grader seen on 16 items: 14 of 16 agree, interval too wide | refused by kappa_lower_below_threshold while point kappa >= 0.6 | refused by kappa_lower_below_threshold,length_probe,position_probe; n 16, agreement 0.875, kappa 0.750, lower bound 0.355, length gap undefined, position gap undefined | PASS |

The 92 percent in the `good` row is the generator setting, not a result. The measured agreement on those 700 items is 0.904, the number in the Actual column. The `too_few` grader is also refused by both probes because 16 items leave too few answers per cell. That is the fail-closed rule, and the test only needs the kappa reason.

## Results

```
PASS grader_good: expected accepted; actual accepted; n 700, agreement 0.904, kappa 0.809, lower bound 0.766, length gap 0.036, position gap 0.132
PASS grader_lenient: expected refused by kappa_lower_below_threshold while raw agreement >= 0.80; actual refused by kappa_lower_below_threshold; n 700, agreement 0.926, kappa 0.325, lower bound 0.189, length gap 0.139, position gap 0.161
PASS grader_random: expected refused by kappa_lower_below_threshold; actual refused by kappa_lower_below_threshold; n 700, agreement 0.494, kappa -0.011, lower bound -0.086, length gap 0.058, position gap 0.182
PASS grader_length_biased: expected refused by length_probe only; actual refused by length_probe; n 700, agreement 0.906, kappa 0.808, lower bound 0.764, length gap 0.382, position gap 0.063
PASS grader_position_biased: expected refused by position_probe only; actual refused by position_probe; n 700, agreement 0.927, kappa 0.854, lower bound 0.815, length gap 0.042, position gap 0.566
PASS grader_too_few: expected refused by kappa_lower_below_threshold while point kappa >= 0.6; actual refused by kappa_lower_below_threshold,length_probe,position_probe; n 16, agreement 0.875, kappa 0.750, lower bound 0.355, length gap undefined, position gap undefined
PASS score_variant: expected good lower bound >= 0.6, lenient lower bound < 0.6; actual good weighted kappa 0.947, lower bound 0.933; lenient weighted kappa -0.000, lower bound -0.038
PASS bootstrap_determinism: expected same seed identical interval, other seed different interval; actual same seed identical=True, other seed different=True
PASS hostile_inputs: expected every hostile input raises ValueError or is refused, never a pass; actual 92/92 hold
PASS bootstrap_reference: expected interval equals an independent bootstrap: n draws, alpha 0.05, undefined = -1.0; actual n 8 alpha 0.05 same; n 8 alpha 0.1 same; n 60 alpha 0.05 same; n 60 alpha 0.1 same
PASS weighted_reference: expected weighted interval equals an independent quadratic bootstrap; actual interval same
PASS gate_arguments: expected gate uses the seed and resamples it is given; actual interval same as reference
PASS default_threshold: expected lower bound 0.5 to 0.6 is refused by the default threshold, kappa reason only; actual refused by kappa_lower_below_threshold; lower bound 0.562
PASS probe_cases: expected each probe rule holds on a fixed case with a known answer; actual 10/10 hold
PASS generator_determinism: expected same seed identical, other seed differs; actual same seed identical=True, other seed differs=True
PASS engine_tests: expected every test in every test file passes and at least one test runs; actual 59/59 pass in 2 files
PASS seed_stability: expected every grader keeps its verdict on 20 other seeds; actual 120/120 verdicts match
control copy: passes every check
mutant kappa_no_chance_term: KILLED (must fail grader_lenient; failed grader_lenient,grader_too_few,bootstrap_reference,gate_arguments,default_threshold,engine_tests,seed_stability)
mutant chance_from_one_rater: KILLED (must fail engine_tests; failed bootstrap_reference,gate_arguments,engine_tests)
mutant gate_on_point_estimate: KILLED (must fail grader_too_few; failed grader_too_few,default_threshold,engine_tests,seed_stability)
mutant gate_on_raw_agreement: KILLED (must fail grader_lenient; failed grader_lenient,grader_too_few,default_threshold,engine_tests,seed_stability)
mutant threshold_strict: KILLED (must fail engine_tests; failed engine_tests)
mutant threshold_reversed: KILLED (must fail grader_good; failed grader_good,grader_lenient,grader_random,grader_length_biased,grader_position_biased,grader_too_few,hostile_inputs,default_threshold,engine_tests,seed_stability)
mutant length_probe_off: KILLED (must fail grader_length_biased; failed grader_length_biased,hostile_inputs,engine_tests,seed_stability)
mutant position_probe_off: KILLED (must fail grader_position_biased; failed grader_position_biased,hostile_inputs,engine_tests,seed_stability)
mutant bootstrap_not_seeded: KILLED (must fail bootstrap_determinism; failed bootstrap_determinism,bootstrap_reference,weighted_reference,gate_arguments,engine_tests)
mutant probe_tolerance_inclusive: KILLED (must fail engine_tests; failed probe_cases,engine_tests)
mutant single_class_check_off: KILLED (must fail engine_tests; failed engine_tests)
mutant undefined_kappa_as_one: KILLED (must fail engine_tests; failed bootstrap_reference,engine_tests)
mutant resample_size_half: KILLED (must fail bootstrap_reference; failed bootstrap_reference,weighted_reference,gate_arguments)
mutant resample_size_n_minus_1: KILLED (must fail bootstrap_reference; failed bootstrap_reference,weighted_reference,gate_arguments)
mutant position_gap_first_vs_last: KILLED (must fail probe_cases; failed probe_cases)
mutant min_cell_1: KILLED (must fail probe_cases; failed probe_cases)
mutant length_cut_mean: KILLED (must fail probe_cases; failed probe_cases)
mutant undefined_resample_scores_1: KILLED (must fail bootstrap_reference; failed bootstrap_reference,engine_tests)
mutant alpha_10_percent: KILLED (must fail bootstrap_reference; failed bootstrap_reference,weighted_reference,gate_arguments)
mutant kappa_min_050: KILLED (must fail default_threshold; failed default_threshold)
mutant probe_tol_030: KILLED (must fail probe_cases; failed probe_cases,engine_tests)
mutant weighted_interval_unweighted_function: KILLED (must fail weighted_reference; failed weighted_reference)
mutant gate_seed_ignored: KILLED (must fail gate_arguments; failed gate_arguments)
mutant gate_resamples_ignored: KILLED (must fail gate_arguments; failed gate_arguments)
mutants killed 24/24
VERIFY 18/18
```

## Limitations

- Two raters only. More than two raters need a different agreement measure.
- Pass or fail labels and 1 to 5 scores only. Free-text rubrics are not scored.
- The human labels are treated as ground truth. Label noise in the human set is not modelled.
- The probes cover length and position only. Other biases are not checked.
- The threshold, the probe tolerance and the resample count are stated choices, not derived ones.
- No real model, no real human labels and no real task were measured.

Requirements: Python 3, pytest
