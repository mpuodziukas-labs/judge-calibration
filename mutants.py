"""Mutation self-check. Weakened copies of the engine are written under .tmp/ (overwritten each run).

A mutant is killed when the check named for it fails. The clean control copy must fail nothing.
Every check verify.py runs is scored. Inside mutant runs only, the copy's default resample count
is cut to CUT_RESAMPLES so the run stays short. Checks that need a given count pass it in.
"""
import os
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import evaluate  # noqa: E402

# name, exact text to replace, replacement, check that must fail
MUTANTS = [
    ("kappa_no_chance_term",
     "    return (n * trace - pe_num) / (n * n - pe_num)",
     "    return trace / n", "grader_lenient"),
    ("chance_from_one_rater",
     "    pe_num = sum(r * c for r, c in zip(rows, cols))",
     "    pe_num = sum(r * r for r in rows)", "engine_tests"),
    ("gate_on_point_estimate",
     "        if not lo >= threshold:",
     "        if not kappa >= threshold:", "grader_too_few"),
    ("gate_on_raw_agreement",
     "        if not lo >= threshold:",
     "        if not agree >= threshold:", "grader_lenient"),
    ("threshold_strict",
     "        if not lo >= threshold:",
     "        if not lo > threshold:", "engine_tests"),
    ("threshold_reversed",
     "        if not lo >= threshold:",
     "        if not lo <= threshold:", "grader_good"),
    ("length_probe_off", "    if not lp.ok:", "    if False:", "grader_length_biased"),
    ("position_probe_off", "    if not pp.ok:", "    if False:", "grader_position_biased"),
    ("bootstrap_not_seeded", "    rng = random.Random(seed)", "    rng = random.Random()",
     "bootstrap_determinism"),
    ("probe_tolerance_inclusive",
     "return Probe(not gap > Fraction(tol), float(gap))",
     "return Probe(not gap >= Fraction(tol), float(gap))", "engine_tests"),
    ("single_class_check_off", "    if len(set(human)) < 2:", "    if False:", "engine_tests"),
    ("undefined_kappa_as_one",
     "    if n * n - pe_num == 0:\n        return None",
     "    if n * n - pe_num == 0:\n        return 1.0", "engine_tests"),
    ("resample_size_half", "        draw = rng.choices(codes, k=n)",
     "        draw = rng.choices(codes, k=n // 2)", "bootstrap_reference"),
    ("resample_size_n_minus_1", "        draw = rng.choices(codes, k=n)",
     "        draw = rng.choices(codes, k=n - 1)", "bootstrap_reference"),
    ("position_gap_first_vs_last", "            gaps.append(max(rates) - min(rates))",
     "            gaps.append(abs(rates[-1] - rates[0]))", "probe_cases"),
    ("min_cell_1", "MIN_CELL = 5 ", "MIN_CELL = 1 ", "probe_cases"),
    ("length_cut_mean", "    cut = statistics.median([it.length for it in items])",
     "    cut = statistics.mean([it.length for it in items])", "probe_cases"),
    ("undefined_resample_scores_1", "values.append(-1.0 if v is None else v)",
     "values.append(1.0 if v is None else v)", "bootstrap_reference"),
    ("alpha_10_percent", "ALPHA = 0.05 ", "ALPHA = 0.10 ", "bootstrap_reference"),
    ("kappa_min_050", "KAPPA_MIN = 0.6 ", "KAPPA_MIN = 0.5 ", "default_threshold"),
    ("probe_tol_030", "PROBE_TOL = 0.25 ", "PROBE_TOL = 0.30 ", "probe_cases"),
    ("weighted_interval_unweighted_function",
     "    return _bootstrap(codes, len(SCORES), weighted_kappa_from_table, resamples, seed, alpha)",
     "    return _bootstrap(codes, len(SCORES), kappa_from_table, resamples, seed, alpha)",
     "weighted_reference"),
    ("gate_seed_ignored", "        lo, hi = bootstrap_kappa_ci(human, grader, resamples, seed)",
     "        lo, hi = bootstrap_kappa_ci(human, grader, resamples)", "gate_arguments"),
    ("gate_resamples_ignored", "        lo, hi = bootstrap_kappa_ci(human, grader, resamples, seed)",
     "        lo, hi = bootstrap_kappa_ci(human, grader, seed=seed)", "gate_arguments"),
]

CUT_RESAMPLES = 100   # default resample count inside mutant and control copies only
RESAMPLES_LINE = "RESAMPLES = 2000"

MutantResult = namedtuple("MutantResult", "name killed failing expected")
Report = namedtuple("Report", "control_ok control_failing mutants")


def apply_edit(src, old, new):
    """Replace exactly one occurrence; refuse a no-op or ambiguous edit."""
    if src.count(old) != 1:
        raise ValueError("edit target found %d times: %r" % (src.count(old), old))
    out = src.replace(old, new)
    if out == src:
        raise ValueError("edit does not change the source: %r" % old)
    return out


def _failing(path, name):
    try:
        mod = evaluate.load_module(path, name)
        return [r.name for r in evaluate.all_checks(mod, path) if not r.ok]
    except Exception as exc:  # a mutant the engine rejects loudly fails every check
        return list(evaluate.CHECK_NAMES) + ["error:%s" % type(exc).__name__]


def _write(directory, src):
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "calibration.py")
    with open(path, "w") as f:
        f.write(src)
    return path


def run(tmpdir, src_path):
    with open(src_path) as f:
        src = f.read()
    if src.count(RESAMPLES_LINE) == 1:
        src = src.replace(RESAMPLES_LINE, "RESAMPLES = %d" % CUT_RESAMPLES)
    control_failing = _failing(_write(os.path.join(tmpdir, "control"), src), "m_control")
    results = []
    for name, old, new, expected in MUTANTS:
        try:
            path = _write(os.path.join(tmpdir, name), apply_edit(src, old, new))
        except ValueError:
            results.append(MutantResult(name, False, [], expected))
            continue
        failing = _failing(path, "m_" + name)
        results.append(MutantResult(name, expected in failing, failing, expected))
    return Report(not control_failing, control_failing, results)
