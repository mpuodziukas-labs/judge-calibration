# SPEC

Each requirement is pass or fail. `verify.py` and the tests check them. Names below match the code.

## Metrics

- R1. `agreement` is the share of items where grader and human labels match. `confusion_matrix` has human labels as rows and grader labels as columns, in the order pass, fail. `class_metrics` gives precision and recall per class and None when the denominator is zero.
- R2. `cohen_kappa` equals (po - pe) / (1 - pe) from the formula, computed in integers. It is None when the denominator is zero. Hand-worked tests: cells 3,1,1,5 give 7/12 and cells 2,2,1,5 give 8/23.
- R3. `bootstrap_kappa_ci` is a percentile bootstrap with 2000 resamples and a fixed seed. A resample with undefined kappa scores -1.0, the lowest kappa there is. Hand-worked test: the percentile rule on 1..100 gives (3, 98).
- R4. `weighted_kappa` uses quadratic weights, 1 - n * observed / expected on the 1 to 5 scale. Hand-worked test: human 1,2,3,5 against grader 1,3,3,4 gives 23/27. The good score grader has a lower bound at or above the threshold and the lenient one has a lower bound below it.

## Gate

- R5. `gate` accepts only when the lower bound of the kappa interval is at or above `KAPPA_MIN` (0.6) and the length probe and the position probe both pass.
- R6. At the exact threshold the gate accepts. One float step below it refuses. A point estimate at or above the threshold with a lower bound below it refuses. Raw agreement of 0.9 with a low kappa refuses.
- R7. A bias probe is computed inside each human class, so human-driven differences do not trigger it. It fails when the gap is above 0.25 and fails closed when it cannot be evaluated. The gap is compared as an exact fraction of counts, so a gap of exactly 1/4 passes and any tolerance below 1/4 refuses it. The tolerance must be a finite number: NaN, infinity, a bool, a string and a huge int raise ValueError.
- R7a. Nothing undefined may help acceptance. A probe that cannot be evaluated fails. A non-finite tolerance is refused. A bootstrap resample whose statistic is undefined scores -1.0, so it can never lift the lower bound. This is pinned by tests and by the `bootstrap_reference` and `probe_cases` checks.

## Graders

- R8. Six seeded synthetic graders have these verdicts: good is accepted. lenient on an unbalanced set, random, and good on 16 items are refused by the kappa lower bound. length_biased is refused by the length probe only. position_biased is refused by the position probe only. The lenient grader has raw agreement of at least 0.80 and the too_few grader has a point kappa at or above 0.6.
- R9. Twenty other generator seeds give the same verdict for every grader. The same seed gives the same items.

## Inputs

- R10. An empty set, one item, labels outside pass and fail, bool or null labels, non-finite or out of range scores, mismatched lengths and bad parameters raise ValueError with a stated message. An int too large for a float (for example 10**400) as a length, threshold, alpha or tolerance is a ValueError, never an OverflowError. Nothing raises a raw traceback to the caller of `verify.py`.
- R11. A set where every human label is the same class has an undefined kappa and is refused. The same holds when the grader gives one class on every item.

## Checks

- R12. The mutation check weakens the engine one rule at a time: kappa without the chance term, chance term from one rater, gate on the point estimate, gate on raw agreement, threshold with the wrong operator in both directions, each bias probe off, unseeded bootstrap, an inclusive probe tolerance, the single-class check off, undefined kappa read as 1.0, resample size n over 2 or n minus 1, position gap as last minus first, MIN_CELL of 1, the mean as the length cut, an undefined resample scored 1.0, ALPHA of 0.10, KAPPA_MIN of 0.5, PROBE_TOL of 0.30, the weighted interval built from the unweighted function, and the gate ignoring its seed or its resamples argument. That is 24 mutants. Each is scored on every check `verify.py` runs, and `verify.py` kills every mutant. An unchanged control copy passes every check. No mutant is equivalent. Inside mutant and control copies only, the default resample count is cut from 2000 to 100 to keep the run short. The checks that need an exact count pass it in.
- R13. `verify.py` ends with `VERIFY N/N` and exits 0 only when N equals the total. Its test check runs every `tests/test_*.py` except `tests/test_spec.py` (which runs `verify.py` itself) and counts the tests of all of them. A test run that executes zero tests, or finds zero files, fails. CI runs every `tests/test_*.py` through `unittest discover`. Any unknown argument prints usage and exits 2. A full run takes under 90 seconds.
- R14. Every README figure is printed by a command and the README Results block equals the live output of `verify.py`. The README states that no real model and no real human labels were measured and lists what is not covered. Every file is ASCII only. The README states that the weights are quadratic and that 92 percent is the generator setting, next to the measured agreement.
- R15. Only `verify.py` and `evaluate.py` are commands. `calibration.py`, `mutants.py`, `scenarios.py` and `hostile_cases.py` are libraries with no command line: run as a script they print nothing and exit 0, and they have no argument handling.

## Commands

| step | command | what it proves |
|---|---|---|
| oracle | `python3 -I verify.py` | prints each check and the mutation self-check, exits 1 on any miss |
| tests | `make test` | the steps in the Makefile test target pass; it prints `need: pip install pytest` and exits 1 when pytest is missing |
| mutants | `make mutants` | exit 1 if any mutant survives or if fewer than 3 are defined |
| regen | `make regen` | nothing is generated, a cold clone stays clean |
| check | `make check` | every tracked python file compiles and SPEC.md exists |
