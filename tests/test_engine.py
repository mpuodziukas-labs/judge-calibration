"""Engine tests: hand-worked metric examples, gate boundaries, probes and hostile inputs.

Run: python3 tests/test_engine.py
Set JC_ENGINE to a file path to test a different engine copy (the mutation check does this).
"""
import importlib.util
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import hostile_cases  # noqa: E402


def _load(path):
    spec = importlib.util.spec_from_file_location("jc_engine_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cal = _load(os.environ.get("JC_ENGINE") or os.path.join(ROOT, "calibration.py"))

P, F = "pass", "fail"


def labels(hp_gp, hp_gf, hf_gp, hf_gf):
    """Build (human, grader) label lists from the four cell counts."""
    human = [P] * (hp_gp + hp_gf) + [F] * (hf_gp + hf_gf)
    grader = [P] * hp_gp + [F] * hp_gf + [P] * hf_gp + [F] * hf_gf
    return human, grader


def mini_set(n=400, agree=0.92, seed=7):
    """A small seeded set with independent metadata, for gate boundary tests."""
    rng = random.Random(seed)
    items = []
    for _ in range(n):
        h = P if rng.random() < 0.5 else F
        g = h if rng.random() < agree else (F if h == P else P)
        items.append((h, g, 20 + int(rng.random() * 380), int(rng.random() * 4)))
    return items


class TestHandWorkedMetrics(unittest.TestCase):
    # Example A: 3 both pass, 1 human pass grader fail, 1 human fail grader pass, 5 both fail.
    # n 10, po 8/10, human pass 4/10, grader pass 4/10, pe .4*.4 + .6*.6 = .52,
    # kappa (.8 - .52) / (1 - .52) = 7/12.
    # Example B: 2, 2, 1, 5. po .7, human pass .4, grader pass .3, pe .12 + .42 = .54,
    # kappa .16 / .46 = 8/23.
    def test_raw_agreement(self):
        h, g = labels(3, 1, 1, 5)
        self.assertAlmostEqual(cal.agreement(h, g), 0.8)
        h, g = labels(2, 2, 1, 5)
        self.assertAlmostEqual(cal.agreement(h, g), 0.7)

    def test_kappa_example_a(self):
        h, g = labels(3, 1, 1, 5)
        self.assertAlmostEqual(cal.cohen_kappa(h, g), 7 / 12, places=12)

    def test_kappa_example_b(self):
        h, g = labels(2, 2, 1, 5)
        self.assertAlmostEqual(cal.cohen_kappa(h, g), 8 / 23, places=12)

    def test_kappa_chance_term_uses_both_raters(self):
        # Chance from the human marginal only would give .18 / .48 = .375; grader only
        # .12 / .42 = .2857. Neither equals 8/23.
        h, g = labels(2, 2, 1, 5)
        k = cal.cohen_kappa(h, g)
        self.assertNotAlmostEqual(k, 0.375, places=3)
        self.assertNotAlmostEqual(k, 0.12 / 0.42, places=3)
        self.assertNotAlmostEqual(k, 0.7, places=3)

    def test_kappa_perfect_and_reversed(self):
        h, g = labels(5, 0, 0, 5)
        self.assertEqual(cal.cohen_kappa(h, g), 1.0)
        h, g = labels(0, 5, 5, 0)
        self.assertEqual(cal.cohen_kappa(h, g), -1.0)

    def test_kappa_undefined_when_both_constant_same_class(self):
        self.assertIsNone(cal.cohen_kappa([P] * 6, [P] * 6))
        self.assertIsNone(cal.cohen_kappa([F] * 6, [F] * 6))

    def test_kappa_zero_when_grader_constant(self):
        h, g = labels(4, 0, 6, 0)
        self.assertEqual(cal.cohen_kappa(h, g), 0.0)

    def test_confusion_matrix(self):
        h, g = labels(3, 1, 1, 5)
        self.assertEqual(cal.confusion_matrix(h, g), [[3, 1], [1, 5]])
        h, g = labels(2, 2, 1, 5)
        self.assertEqual(cal.confusion_matrix(h, g), [[2, 2], [1, 5]])

    def test_per_class_precision_recall(self):
        m = cal.class_metrics([[2, 2], [1, 5]])
        # pass: precision 2 of 3 grader passes, recall 2 of 4 human passes
        self.assertAlmostEqual(m[P][0], 2 / 3)
        self.assertAlmostEqual(m[P][1], 2 / 4)
        # fail: precision 5 of 7 grader fails, recall 5 of 6 human fails
        self.assertAlmostEqual(m[F][0], 5 / 7)
        self.assertAlmostEqual(m[F][1], 5 / 6)

    def test_per_class_undefined_is_none(self):
        m = cal.class_metrics([[4, 0], [6, 0]])  # grader never says fail
        self.assertIsNone(m[F][0])
        self.assertAlmostEqual(m[F][1], 0.0)
        self.assertAlmostEqual(m[P][0], 0.4)

    def test_weighted_kappa_hand_example(self):
        # human 1,2,3,5 and grader 1,3,3,4. Squared gaps 0,1,0,1, mean 1/2.
        # Expected mean squared gap from the marginals is 3.375. kappa_w = 1 - .5/3.375 = 23/27.
        k = cal.weighted_kappa([1, 2, 3, 5], [1, 3, 3, 4])
        self.assertAlmostEqual(k, 23 / 27, places=12)

    def test_weighted_kappa_perfect_and_undefined(self):
        self.assertEqual(cal.weighted_kappa([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]), 1.0)
        self.assertIsNone(cal.weighted_kappa([3, 3, 3], [3, 3, 3]))

    def test_weighted_kappa_penalises_far_misses_more(self):
        near = cal.weighted_kappa([1, 2, 3, 4, 5, 3], [2, 3, 3, 4, 4, 3])
        far = cal.weighted_kappa([1, 2, 3, 4, 5, 3], [5, 4, 3, 2, 1, 3])
        self.assertGreater(near, far)

    def test_percentile_interval_hand_example(self):
        # 100 values 1..100, alpha .05: lower index floor(2.5) = 2 -> 3; upper ceil(97.5) = 98 -> 98.
        self.assertEqual(cal.percentile_interval(list(range(100, 0, -1)), 0.05), (3, 98))
        # 2000 values 1..2000: lower index 50 -> 51; upper ceil(1950) = 1950 -> 1950.
        self.assertEqual(cal.percentile_interval(list(range(1, 2001)), 0.05), (51, 1950))


class TestBootstrap(unittest.TestCase):
    def test_same_seed_same_interval(self):
        h, g = labels(40, 5, 8, 47)
        a = cal.bootstrap_kappa_ci(h, g, resamples=300, seed=5)
        b = cal.bootstrap_kappa_ci(h, g, resamples=300, seed=5)
        self.assertEqual(a, b)

    def test_other_seed_other_interval(self):
        h, g = labels(40, 5, 8, 47)
        a = cal.bootstrap_kappa_ci(h, g, resamples=300, seed=5)
        b = cal.bootstrap_kappa_ci(h, g, resamples=300, seed=6)
        self.assertNotEqual(a, b)

    def test_default_seed_is_fixed_across_calls(self):
        h, g = labels(40, 5, 8, 47)
        self.assertEqual(cal.bootstrap_kappa_ci(h, g, resamples=300),
                         cal.bootstrap_kappa_ci(h, g, resamples=300))

    def test_perfect_agreement_interval_is_one(self):
        h, g = labels(60, 0, 0, 60)
        self.assertEqual(cal.bootstrap_kappa_ci(h, g, resamples=200), (1.0, 1.0))

    def test_interval_is_ordered_and_wider_for_fewer_items(self):
        big = cal.bootstrap_kappa_ci(*labels(160, 20, 20, 160), resamples=400)
        small = cal.bootstrap_kappa_ci(*labels(16, 2, 2, 16), resamples=400)
        self.assertLessEqual(big[0], big[1])
        self.assertGreater(big[0], small[0])
        self.assertGreater(small[1] - small[0], big[1] - big[0])

    def test_weighted_interval_runs_and_is_seeded(self):
        h = [1, 2, 3, 4, 5] * 20
        g = [1, 2, 3, 4, 4] * 20
        a = cal.bootstrap_weighted_kappa_ci(h, g, resamples=200, seed=3)
        self.assertEqual(a, cal.bootstrap_weighted_kappa_ci(h, g, resamples=200, seed=3))
        self.assertLessEqual(a[0], a[1])


class TestGate(unittest.TestCase):
    def test_clean_set_is_accepted_at_default_threshold(self):
        v = cal.gate(mini_set(), resamples=300)
        self.assertTrue(v.accepted, v)
        self.assertEqual(tuple(v.reasons), ())

    def test_exact_threshold_accepts_and_one_step_above_refuses(self):
        v = cal.gate(mini_set(), resamples=300)
        lo = v.ci_low
        eq = cal.gate(mini_set(), threshold=lo, resamples=300)
        self.assertTrue(eq.accepted, "lower bound equal to the threshold must accept")
        up = cal.gate(mini_set(), threshold=math.nextafter(lo, math.inf), resamples=300)
        self.assertFalse(up.accepted, "one step above the lower bound must refuse")
        self.assertIn("kappa_lower_below_threshold", up.reasons)
        down = cal.gate(mini_set(), threshold=math.nextafter(lo, -math.inf), resamples=300)
        self.assertTrue(down.accepted)

    def test_gate_uses_lower_bound_not_point_estimate(self):
        # 16 items, 2 errors: point kappa .75 is above .6 but the interval reaches far below.
        items = [(P, P, 10 + i * 20, i % 4) for i in range(7)] + [(P, F, 150, 0)]
        items += [(F, F, 20 + i * 20, i % 4) for i in range(7)] + [(F, P, 170, 1)]
        v = cal.gate(items, resamples=500)
        self.assertGreaterEqual(v.kappa, 0.6)
        self.assertLess(v.ci_low, 0.6)
        self.assertFalse(v.accepted)
        self.assertIn("kappa_lower_below_threshold", v.reasons)

    def test_raw_agreement_alone_never_accepts(self):
        # 90 of 100 human labels are pass; the grader passes everything: agreement .9, kappa 0.
        items = [(P, P, 20 + i, i % 4) for i in range(90)] + [(F, P, 30 + i, i % 4) for i in range(10)]
        v = cal.gate(items, resamples=300)
        self.assertAlmostEqual(v.agreement, 0.9)
        self.assertFalse(v.accepted)

    def test_gate_is_deterministic(self):
        self.assertEqual(cal.gate(mini_set(), resamples=300), cal.gate(mini_set(), resamples=300))

    def test_verdict_fields(self):
        v = cal.gate(mini_set(), resamples=300)
        self.assertEqual(v.n, 400)
        self.assertLessEqual(v.ci_low, v.kappa)
        self.assertGreaterEqual(v.ci_high, v.kappa)

    def test_undefined_kappa_is_reported_not_computed(self):
        v = cal.gate([(P, P, 20 + i, i % 4) for i in range(40)], resamples=200)
        self.assertIsNone(v.kappa)
        self.assertIsNone(v.ci_low)
        self.assertFalse(v.accepted)
        self.assertIn("kappa_undefined", v.reasons)
        self.assertIn("human_single_class", v.reasons)

    def test_single_human_class_refused_even_with_defined_kappa(self):
        items = [(P, P if i % 2 else F, 20 + i, i % 4) for i in range(40)]
        v = cal.gate(items, resamples=200)
        self.assertIsNotNone(v.kappa)
        self.assertIn("human_single_class", v.reasons)
        self.assertFalse(v.accepted)


def probe_items(short_fail_pass, long_fail_pass, per_cell=8):
    """Fail-class items with grader pass counts per stratum, plus an unbiased pass class."""
    items = []
    for length, k in ((10, short_fail_pass), (100, long_fail_pass)):
        for i in range(per_cell):
            items.append((F, P if i < k else F, length, i % 4))
        for i in range(per_cell):
            items.append((P, P, length, i % 4))
    return items


class TestProbes(unittest.TestCase):
    def test_length_gap_equal_to_tolerance_passes(self):
        # fail class: short 0 of 8 pass, long 2 of 8 pass: gap exactly .25.
        pr = cal.length_probe(probe_items(0, 2))
        self.assertAlmostEqual(pr.gap, 0.25)
        self.assertTrue(pr.ok)

    def test_length_gap_one_step_above_tolerance_fails(self):
        pr = cal.length_probe(probe_items(0, 3))
        self.assertAlmostEqual(pr.gap, 0.375)
        self.assertFalse(pr.ok)

    def test_length_gap_is_checked_in_both_directions(self):
        self.assertFalse(cal.length_probe(probe_items(3, 0)).ok)

    def test_length_tolerance_argument(self):
        self.assertFalse(cal.length_probe(probe_items(0, 2), tol=0.2499).ok)
        self.assertTrue(cal.length_probe(probe_items(0, 2), tol=0.25).ok)

    def test_length_probe_not_evaluable_fails_closed(self):
        items = [(h, g, 50, p) for h, g, _l, p in mini_set(60)]
        pr = cal.length_probe(items)
        self.assertIsNone(pr.gap)
        self.assertFalse(pr.ok)

    def test_length_probe_ignores_human_driven_difference(self):
        # Long answers are mostly correct, and the grader tracks the human exactly:
        # the raw pass rate differs by length but the within-class gap is zero.
        items = []
        for i in range(40):
            items.append((P, P, 100, i % 4))
        for i in range(10):
            items.append((F, F, 100, i % 4))
        for i in range(10):
            items.append((P, P, 10, i % 4))
        for i in range(40):
            items.append((F, F, 10, i % 4))
        pr = cal.length_probe(items)
        self.assertEqual(pr.gap, 0.0)
        self.assertTrue(pr.ok)

    def _pos_items(self, rates):
        """Fail-class items, 8 per position; rates = grader pass counts per position."""
        items = []
        for pos in range(4):
            for i in range(8):
                items.append((F, P if i < rates[pos] else F, 10 + i * 30, pos))
            for i in range(8):
                items.append((P, P, 10 + i * 30, pos))
        return items

    def test_position_gap_equal_to_tolerance_passes(self):
        pr = cal.position_probe(self._pos_items([2, 0, 0, 0]))
        self.assertAlmostEqual(pr.gap, 0.25)
        self.assertTrue(pr.ok)

    def test_position_gap_above_tolerance_fails(self):
        pr = cal.position_probe(self._pos_items([3, 0, 0, 0]))
        self.assertAlmostEqual(pr.gap, 0.375)
        self.assertFalse(pr.ok)

    def test_position_gap_uses_max_minus_min_over_positions(self):
        pr = cal.position_probe(self._pos_items([0, 1, 2, 4]))
        self.assertAlmostEqual(pr.gap, 0.5)

    def test_position_probe_not_evaluable_fails_closed(self):
        items = [(h, g, l, 2) for h, g, l, _p in mini_set(60)]
        pr = cal.position_probe(items)
        self.assertIsNone(pr.gap)
        self.assertFalse(pr.ok)

    def test_gate_refuses_length_bias_with_high_kappa(self):
        rng = random.Random(11)
        items = []
        for _ in range(500):
            h = P if rng.random() < 0.5 else F
            long = rng.random() < 0.5
            if h == P:
                g = P if rng.random() < 0.97 else F
            else:
                g = P if rng.random() < (0.40 if long else 0.02) else F
            items.append((h, g, 300 if long else 50, int(rng.random() * 4)))
        v = cal.gate(items, resamples=300)
        self.assertEqual(tuple(v.reasons), ("length_probe",), v)

    def test_gate_refuses_position_bias_with_high_kappa(self):
        rng = random.Random(12)
        items = []
        for _ in range(500):
            h = P if rng.random() < 0.5 else F
            pos = int(rng.random() * 4)
            if h == P:
                g = P if rng.random() < 0.97 else F
            else:
                g = P if rng.random() < (0.55 if pos == 0 else 0.02) else F
            items.append((h, g, 20 + int(rng.random() * 380), pos))
        v = cal.gate(items, resamples=300)
        self.assertEqual(tuple(v.reasons), ("position_probe",), v)


class TestHostileInputs(unittest.TestCase):
    def test_cases_exist(self):
        self.assertGreaterEqual(len(hostile_cases.CASES), 60)

    def test_every_case(self):
        failed = []
        for case in hostile_cases.CASES:
            ok, detail = hostile_cases.run_case(cal, case)
            if not ok:
                failed.append((case[0], detail))
        self.assertEqual(failed, [])

    def test_value_error_is_the_exact_type(self):
        with self.assertRaises(ValueError) as cm:
            cal.gate([])
        self.assertIs(type(cm.exception), ValueError)


if __name__ == "__main__":
    unittest.main(verbosity=1)
