"""Checks run by verify.py. Each returns a Result(name, ok, expected, actual).

Run: /usr/bin/python3 -I evaluate.py [--table | --params]
Set JC_ENGINE to a file path to check a different engine copy.
"""
import glob
import importlib.util
import math
import os
import random
import re
import subprocess
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import hostile_cases  # noqa: E402
import scenarios  # noqa: E402

Result = namedtuple("Result", "name ok expected actual")

ENGINE = os.path.join(HERE, "calibration.py")
TESTS_DIR = os.path.join(HERE, "tests")
TEST_SKIPPED = "test_spec.py"   # it runs verify.py itself, so verify.py cannot run it
OTHER_SEEDS = 20
LOOKS_ACCURATE = 0.8   # a grader at or above this raw agreement "looks accurate"
CHECK_NAMES = ["grader_good", "grader_lenient", "grader_random", "grader_length_biased",
               "grader_position_biased", "grader_too_few", "score_variant",
               "bootstrap_determinism", "hostile_inputs", "bootstrap_reference",
               "weighted_reference", "gate_arguments", "default_threshold", "probe_cases",
               "generator_determinism", "engine_tests", "seed_stability"]


def load_module(path, name="jc_engine"):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _f(x):
    return "undefined" if x is None else "%.3f" % x


def scenario_ok(cal, sc):
    """Return (ok, verdict). The extra conditions show why each grader is a useful case."""
    v = cal.gate(sc.items)
    if v.accepted != sc.accepted:
        return False, v
    if sc.exact:
        ok = tuple(v.reasons) == tuple(sc.reasons)
    else:
        ok = all(r in v.reasons for r in sc.reasons)
    if sc.name == "lenient":
        ok = ok and v.agreement >= LOOKS_ACCURATE
    if sc.name == "too_few":
        ok = ok and v.kappa is not None and v.kappa >= cal.KAPPA_MIN
    return ok, v


def _expected(sc, cal):
    if sc.accepted:
        return "accepted"
    if sc.exact:
        text = "refused by %s only" % sc.reasons[0]
    else:
        text = "refused by %s" % sc.reasons[0]
    if sc.name == "lenient":
        text += " while raw agreement >= %.2f" % LOOKS_ACCURATE
    if sc.name == "too_few":
        text += " while point kappa >= %s" % cal.KAPPA_MIN
    return text


def _actual(v):
    head = "accepted" if v.accepted else "refused by " + ",".join(v.reasons)
    return "%s; n %d, agreement %s, kappa %s, lower bound %s, length gap %s, position gap %s" % (
        head, v.n, _f(v.agreement), _f(v.kappa), _f(v.ci_low), _f(v.length_gap), _f(v.position_gap))


def scenario_results(cal, seed=scenarios.SEED):
    out = []
    for sc in scenarios.generate(seed):
        ok, v = scenario_ok(cal, sc)
        out.append(Result("grader_" + sc.name, ok, _expected(sc, cal), _actual(v)))
    return out


def score_check(cal, seed=scenarios.SEED):
    parts, ok = [], True
    for kind, want_ok in (("good", True), ("lenient", False)):
        pairs = scenarios.score_pairs(seed, kind)
        h, g = [p[0] for p in pairs], [p[1] for p in pairs]
        k = cal.weighted_kappa(h, g)
        lo, _hi = cal.bootstrap_weighted_kappa_ci(h, g)
        ok = ok and (lo >= cal.KAPPA_MIN) == want_ok
        parts.append("%s weighted kappa %s, lower bound %s" % (kind, _f(k), _f(lo)))
    return Result("score_variant", ok,
                  "good lower bound >= %s, lenient lower bound < %s" % (cal.KAPPA_MIN, cal.KAPPA_MIN),
                  "; ".join(parts))


def bootstrap_determinism(cal, seed=scenarios.SEED):
    sc = scenarios.generate(seed)[0]
    a = cal.gate(sc.items)
    b = cal.gate(sc.items)
    h = [it[0] for it in sc.items]
    g = [it[1] for it in sc.items]
    other = cal.bootstrap_kappa_ci(h, g, seed=cal.BOOT_SEED + 1)
    same = a == b
    differs = (a.ci_low, a.ci_high) != other
    return Result("bootstrap_determinism", same and differs,
                  "same seed identical interval, other seed different interval",
                  "same seed identical=%s, other seed different=%s" % (same, differs))


def generator_determinism():
    a = scenarios.generate(scenarios.SEED)
    b = scenarios.generate(scenarios.SEED)
    c = scenarios.generate(scenarios.SEED + 1)
    same = [s.items for s in a] == [s.items for s in b]
    differs = all(x.items != y.items for x, y in zip(a, c))
    return Result("generator_determinism", same and differs,
                  "same seed identical, other seed differs",
                  "same seed identical=%s, other seed differs=%s" % (same, differs))


def hostile_check(cal):
    held = sum(1 for case in hostile_cases.CASES if hostile_cases.run_case(cal, case)[0])
    total = len(hostile_cases.CASES)
    return Result("hostile_inputs", total > 0 and held == total,
                  "every hostile input raises ValueError or is refused, never a pass",
                  "%d/%d hold" % (held, total))


def test_files(tests_dir=TESTS_DIR):
    """Every tests/test_*.py except the one that runs verify.py itself."""
    return [f for f in sorted(glob.glob(os.path.join(tests_dir, "test_*.py")))
            if os.path.basename(f) != TEST_SKIPPED]


def _run_test_file(engine_path, test_file):
    env = dict(os.environ)
    env["JC_ENGINE"] = engine_path
    p = subprocess.run([sys.executable, "-I", test_file], capture_output=True, text=True,
                       timeout=300, env=env, cwd=HERE)
    m = re.search(r"^Ran (\d+) tests?", p.stderr, re.M)
    ran = int(m.group(1)) if m else 0
    return p.returncode, ran


def unit_check(engine_path, test_file=None, tests_dir=TESTS_DIR):
    """Run test files against the engine at engine_path. Zero tests run, or zero files, fails."""
    files = [test_file] if test_file else test_files(tests_dir)
    ran_total = failed = 0
    for f in files:
        code, ran = _run_test_file(engine_path, f)
        ran_total += ran
        if code != 0 or ran == 0:
            failed += 1
    ok = bool(files) and failed == 0 and ran_total > 0
    return Result("engine_tests", ok,
                  "every test in every test file passes and at least one test runs",
                  "%d/%d pass in %d files" % (ran_total, ran_total, len(files)) if ok
                  else "failing (%d of %d files bad, %d ran)" % (failed, len(files), ran_total))


def seed_check(cal):
    total = bad = 0
    for k in range(1, OTHER_SEEDS + 1):
        for sc in scenarios.generate(scenarios.SEED + k):
            total += 1
            if not scenario_ok(cal, sc)[0]:
                bad += 1
    return Result("seed_stability", total > 0 and bad == 0,
                  "every grader keeps its verdict on %d other seeds" % OTHER_SEEDS,
                  "%d/%d verdicts match" % (total - bad, total))


# ---------------------------------------------------------------- rule checks
# Small fixed cases with a known right answer, so each engine rule has a check that fails when
# the rule is changed. The bootstrap reference below is written separately from calibration.py.

REF_TOL = 1e-9


def _ref_percentiles(values, alpha):
    s = sorted(values)
    b = len(s)
    return s[int(alpha / 2 * b + 1e-9)], s[int(math.ceil((1 - alpha / 2) * b - 1e-9)) - 1]


def _ref_kappa(t):
    n = sum(sum(r) for r in t)
    po = sum(t[i][i] for i in range(len(t)))
    pe = sum(sum(t[i]) * sum(r[i] for r in t) for i in range(len(t)))
    return None if n * n == pe else (n * po - pe) / (n * n - pe)


def _ref_quadratic(t):
    k = len(t)
    n = sum(sum(r) for r in t)
    rows = [sum(r) for r in t]
    cols = [sum(r[j] for r in t) for j in range(k)]
    obs = sum((i - j) ** 2 * t[i][j] for i in range(k) for j in range(k))
    exp = sum((i - j) ** 2 * rows[i] * cols[j] for i in range(k) for j in range(k))
    return None if exp == 0 else 1 - n * obs / exp


def ref_interval(codes, k, stat, resamples, seed, alpha=0.05):
    """Percentile bootstrap: n draws per resample, undefined statistic scores -1.0."""
    rng = random.Random(seed)
    vals = []
    for _ in range(resamples):
        draw = rng.choices(codes, k=len(codes))
        t = [[0] * k for _ in range(k)]
        for c in draw:
            t[c // k][c % k] += 1
        v = stat(t)
        vals.append(-1.0 if v is None else v)
    return _ref_percentiles(vals, alpha)


def _near(a, b):
    return all(abs(x - y) <= REF_TOL for x, y in zip(a, b))


def _label_codes(human, grader):
    return [(0 if h == "pass" else 1) * 2 + (0 if g == "pass" else 1) for h, g in zip(human, grader)]


def _spread_set(n, err_every):
    """n items, human alternates pass and fail, grader wrong on every err_every-th item."""
    out = []
    for i in range(n):
        h = "pass" if i % 2 == 0 else "fail"
        g = ("fail" if h == "pass" else "pass") if i % err_every == 0 else h
        out.append((h, g, 20 + (i * 7) % 300, (i * 3 + i // 4) % 4))
    return out


def _small_sets():
    thin = ["pass"] * 7 + ["fail"]
    mid_h = ["pass" if i % 5 else "fail" for i in range(60)]
    mid_g = [("fail" if h == "pass" else "pass") if i % 6 == 0 else h
             for i, h in enumerate(mid_h)]
    return [(thin, list(thin)), (mid_h, mid_g)]


def bootstrap_reference(cal):
    parts, ok = [], True
    for human, grader in _small_sets():
        codes = _label_codes(human, grader)
        for kw, alpha in (({}, 0.05), ({"alpha": 0.10}, 0.10)):
            want = ref_interval(codes, 2, _ref_kappa, 150, 12345, alpha)
            got = cal.bootstrap_kappa_ci(human, grader, resamples=150, seed=12345, **kw)
            good = _near(got, want)
            ok = ok and good
            parts.append("n %d alpha %s %s" % (len(human), alpha, "same" if good else "differs"))
    return Result("bootstrap_reference", ok,
                  "interval equals an independent bootstrap: n draws, alpha 0.05, undefined = -1.0",
                  "; ".join(parts))


def weighted_reference(cal):
    pairs = scenarios.score_pairs(scenarios.SEED, "good")
    h, g = [p[0] for p in pairs], [p[1] for p in pairs]
    codes = [(a - 1) * 5 + (b - 1) for a, b in pairs]
    want = ref_interval(codes, 5, _ref_quadratic, 150, 777)
    got = cal.bootstrap_weighted_kappa_ci(h, g, resamples=150, seed=777)
    ok = _near(got, want)
    return Result("weighted_reference", ok,
                  "weighted interval equals an independent quadratic bootstrap",
                  "interval %s" % ("same" if ok else "differs"))


def gate_arguments(cal):
    items = _spread_set(200, 6)
    human = [it[0] for it in items]
    grader = [it[1] for it in items]
    want = ref_interval(_label_codes(human, grader), 2, _ref_kappa, 150, 99)
    v = cal.gate(items, resamples=150, seed=99)
    ok = _near((v.ci_low, v.ci_high), want)
    return Result("gate_arguments", ok,
                  "gate uses the seed and resamples it is given",
                  "interval %s" % ("same as reference" if ok else "differs from reference"))


def default_threshold(cal):
    v = cal.gate(_spread_set(200, 6), resamples=500)
    ok = (not v.accepted and tuple(v.reasons) == ("kappa_lower_below_threshold",)
          and 0.5 <= v.ci_low < 0.6)
    return Result("default_threshold", ok,
                  "lower bound 0.5 to 0.6 is refused by the default threshold, kappa reason only",
                  "%s; lower bound %s" % ("accepted" if v.accepted else
                                          "refused by " + ",".join(v.reasons), _f(v.ci_low)))


def _cell(label, length, position, n_pass, n):
    return [(label, "pass" if i < n_pass else "fail", length, position) for i in range(n)]


def _length_set(p_short, p_long, f_short, f_long, p_short_pass):
    """Class pass: p_short short answers (p_short_pass of them passed), p_long long answers that
    all failed. Class fail: all failed. Short and long counts match so the median splits them."""
    return (_cell("pass", 10, 0, p_short_pass, p_short) + _cell("pass", 100, 1, 0, p_long)
            + _cell("fail", 10, 2, 0, f_short) + _cell("fail", 100, 3, 0, f_long))


def _position_set(*cells):
    out = _cell("fail", 50, 0, 0, 10) + _cell("fail", 50, 1, 0, 10)
    for pos, n_pass, n in cells:
        out += _cell("pass", 50, pos, n_pass, n)
    return out


def _median_set():
    """Per class: lengths 10 to 39 and ten of length 1000. The grader passes lengths 10 to 19 and
    30 to 39. Split at the median the long and short pass rates are equal, split at the mean
    they are not."""
    out = []
    for label in ("pass", "fail"):
        for i, length in enumerate(list(range(10, 40)) + [1000] * 10):
            grader = "pass" if (10 <= length < 20 or 30 <= length < 40) else "fail"
            out.append((label, grader, length, i % 4))
    return out


def probe_cases(cal):
    q = (_cell("pass", 50, 0, 2, 6) + _cell("pass", 50, 1, 7, 12)
         + _cell("fail", 50, 0, 0, 6) + _cell("fail", 50, 1, 0, 12))
    near_025 = math.nextafter(0.25, 0)
    cases = [
        ("position gap is max minus min",
         (lambda p: not p.ok and abs(p.gap - 0.4) < REF_TOL)(cal.position_probe(
             _position_set((0, 5, 10), (1, 9, 10), (2, 5, 10))))),
        ("position cell of 4 is skipped",
         cal.position_probe(_position_set((0, 4, 4), (1, 5, 10), (2, 5, 10))).ok),
        ("position cell of 5 is used",
         not cal.position_probe(_position_set((0, 5, 5), (1, 5, 10), (2, 5, 10))).ok),
        ("length cell of 4 is skipped",
         cal.length_probe(_length_set(4, 14, 15, 5, 4)).ok),
        ("length cell of 5 is used",
         not cal.length_probe(_length_set(5, 13, 13, 5, 5)).ok),
        ("length cut is the median", cal.length_probe(_median_set()).ok),
        ("default tolerance refuses a 0.28 gap",
         not cal.position_probe(_position_set((0, 11, 25), (1, 18, 25))).ok),
        ("default tolerance keeps a 0.20 gap",
         cal.position_probe(_position_set((0, 10, 25), (1, 15, 25))).ok),
        ("exact 1/4 gap passes", cal.position_probe(q).ok),
        ("exact 1/4 gap fails below 1/4", not cal.position_probe(q, tol=near_025).ok),
    ]
    bad = [name for name, ok in cases if not ok]
    return Result("probe_cases", not bad,
                  "each probe rule holds on a fixed case with a known answer",
                  "%d/%d hold%s" % (len(cases) - len(bad), len(cases),
                                    "; failing: " + ", ".join(bad) if bad else ""))


def rule_checks(cal):
    return [bootstrap_reference(cal), weighted_reference(cal), gate_arguments(cal),
            default_threshold(cal), probe_cases(cal)]


def engine_checks(cal, engine_path=None):
    """The checks that only need the loaded engine."""
    return (scenario_results(cal) + [score_check(cal), bootstrap_determinism(cal),
                                     hostile_check(cal)] + rule_checks(cal))


def all_checks(cal, engine_path):
    """Every check verify.py runs, in its order. Mutants are scored on exactly these."""
    return (engine_checks(cal) + [generator_determinism(), unit_check(engine_path),
                                  seed_check(cal)])


def format_line(r):
    return "%s %s: expected %s; actual %s" % ("PASS" if r.ok else "FAIL", r.name, r.expected, r.actual)


def table(cal):
    rows = ["| Grader | What it does | Expected | Actual | Result |", "|---|---|---|---|---|"]
    by_name = {s.name: s for s in scenarios.generate(scenarios.SEED)}
    for r in scenario_results(cal):
        sc = by_name[r.name[len("grader_"):]]
        desc = sc.description
        if sc.name == "good":
            desc += "; measured agreement %s" % _f(
                cal.agreement([i[0] for i in sc.items], [i[1] for i in sc.items]))
        rows.append("| %s | %s | %s | %s | %s |" % (sc.name, desc, r.expected, r.actual,
                                                  "PASS" if r.ok else "FAIL"))
    return rows


def params(cal):
    return ["kappa_threshold %s" % cal.KAPPA_MIN,
            "interval percentile bootstrap, %d percent two-sided" % round((1 - cal.ALPHA) * 100),
            "resamples %d" % cal.RESAMPLES,
            "bootstrap_seed %d" % cal.BOOT_SEED,
            "probe_tolerance %s" % cal.PROBE_TOL,
            "probe_min_cell %d" % cal.MIN_CELL,
            "generator_seed %d" % scenarios.SEED,
            "items_per_grader %d" % scenarios.N_ITEMS,
            "items_too_few %d" % scenarios.N_FEW,
            "score_pairs %d" % scenarios.N_SCORES,
            "other_seeds %d" % OTHER_SEEDS]


USAGE = "usage: evaluate.py [--table | --params]"


def main(argv):
    if argv not in ([], ["--table"], ["--params"]):
        print(USAGE, file=sys.stderr)
        return 2
    path = os.environ.get("JC_ENGINE") or ENGINE
    cal = load_module(path)
    if argv == ["--table"]:
        print("\n".join(table(cal)))
        return 0
    if argv == ["--params"]:
        print("\n".join(params(cal)))
        return 0
    results = engine_checks(cal)
    for r in results:
        print(format_line(r))
    n = sum(1 for r in results if r.ok)
    print("checks %d/%d" % (n, len(results)))
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
