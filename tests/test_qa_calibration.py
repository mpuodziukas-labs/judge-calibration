"""Adversarial QA tests: float-unsafe probe tolerance, huge ints, non-finite tolerance, undefined
bootstrap resamples. Set JC_ENGINE to a file path to test a different engine copy.

Run: /usr/bin/python3 -I tests/test_qa_calibration.py
"""
import importlib.util
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("qa_engine", os.environ.get("JC_ENGINE") or os.path.join(ROOT, "calibration.py"))
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

P, F = "pass", "fail"


def cell_items(label, pos, n_pass, n):
    return [(label, P if i < n_pass else F, 50 + i, pos) for i in range(n)]


def exact_quarter_set():
    """Human class pass: position 0 has 2 of 6 grader passes, position 1 has 7 of 12.
    The gap is exactly 1/4 in rational arithmetic. Class fail is flat."""
    items = cell_items(P, 0, 2, 6) + cell_items(P, 1, 7, 12)
    items += cell_items(F, 0, 0, 6) + cell_items(F, 1, 0, 12)
    return items


class TestBoundaries(unittest.TestCase):
    def test_gate_accepts_at_exact_lower_bound_and_refuses_one_step_above(self):
        import random
        rng = random.Random(3)
        items = []
        for _ in range(400):
            h = P if rng.random() < 0.5 else F
            g = h if rng.random() < 0.92 else (F if h == P else P)
            items.append((h, g, 20 + int(rng.random() * 380), int(rng.random() * 4)))
        v = cal.gate(items)
        self.assertTrue(v.accepted)
        self.assertTrue(cal.gate(items, threshold=v.ci_low).accepted)
        self.assertFalse(cal.gate(items, threshold=math.nextafter(v.ci_low, 2)).accepted)

    def test_DEFECT_probe_gap_of_exactly_one_quarter_is_not_above_tolerance(self):
        p = cal.position_probe(exact_quarter_set())
        self.assertTrue(p.ok, "gap %r is exactly 1/4 and must not be above 0.25" % p.gap)

    def test_probe_gap_just_above_tolerance_fails(self):
        items = cell_items(P, 0, 2, 6) + cell_items(P, 1, 8, 12)
        items += cell_items(F, 0, 0, 6) + cell_items(F, 1, 0, 12)
        self.assertFalse(cal.position_probe(items).ok)

    def test_DEFECT_probe_tolerance_nan_must_not_accept(self):
        biased = [(F, P if i > 5 else F, 20 + i, i % 4) for i in range(40)]
        biased += [(P, P, 20 + i, i % 4) for i in range(40)]
        with self.assertRaises(ValueError):
            cal.length_probe(biased, tol=float("nan"))

    def test_exact_quarter_is_the_edge_on_both_sides(self):
        items = exact_quarter_set()
        self.assertTrue(cal.position_probe(items, tol=0.25).ok)
        self.assertFalse(cal.position_probe(items, tol=math.nextafter(0.25, 0)).ok)

    def test_probe_gap_one_hundredth_above_quarter_fails(self):
        items = cell_items(P, 0, 30, 100) + cell_items(P, 1, 56, 100)
        items += cell_items(F, 0, 0, 100) + cell_items(F, 1, 0, 100)
        self.assertFalse(cal.position_probe(items).ok)

    def test_length_probe_exact_quarter_passes_and_next_step_fails(self):
        def block(label, length, n_pass, n):
            return [(label, P if i < n_pass else F, length, i % 4) for i in range(n)]
        items = block(P, 10, 2, 6) + block(P, 100, 7, 12) + block(F, 10, 0, 12) + block(F, 100, 0, 6)
        self.assertTrue(cal.length_probe(items, tol=0.25).ok)
        self.assertFalse(cal.length_probe(items, tol=math.nextafter(0.25, 0)).ok)
        items = block(P, 10, 2, 6) + block(P, 100, 8, 12) + block(F, 10, 0, 12) + block(F, 100, 0, 6)
        self.assertFalse(cal.length_probe(items, tol=0.25).ok)

    def test_probe_tolerance_must_be_finite_for_both_probes(self):
        items = exact_quarter_set()
        for bad in (float("nan"), float("inf"), float("-inf"), 10 ** 400, True, None, "0.25"):
            for probe in (cal.length_probe, cal.position_probe):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    probe(items, tol=bad)

    def test_probe_tolerance_zero_and_one_are_allowed(self):
        items = exact_quarter_set()
        self.assertFalse(cal.position_probe(items, tol=0).ok)
        self.assertTrue(cal.position_probe(items, tol=1).ok)


class TestUndefinedResample(unittest.TestCase):
    def test_undefined_resample_scores_the_lowest_possible_kappa(self):
        h = [P] * 7 + [F]
        lo, hi = cal.bootstrap_kappa_ci(h, list(h), resamples=200, seed=1)
        self.assertEqual(lo, -1.0)
        self.assertEqual(hi, 1.0)

    def test_undefined_weighted_resample_scores_the_lowest_possible_kappa(self):
        h = [1, 1, 1, 1, 1, 1, 1, 5]
        lo, hi = cal.bootstrap_weighted_kappa_ci(h, list(h), resamples=200, seed=1)
        self.assertEqual(lo, -1.0)


class TestHostile(unittest.TestCase):
    def _items(self):
        return [("pass" if i % 2 == 0 else "fail",) * 2 + (20 + i, i % 4) for i in range(40)]

    def test_DEFECT_huge_int_length_raises_value_error(self):
        items = self._items()
        items[3] = ("pass", "pass", 10 ** 400, 0)
        with self.assertRaises(ValueError):
            cal.gate(items, resamples=200)

    def test_DEFECT_huge_int_threshold_raises_value_error(self):
        with self.assertRaises(ValueError):
            cal.gate(self._items(), threshold=10 ** 400, resamples=200)

    def test_DEFECT_huge_int_alpha_raises_value_error(self):
        h = [P, F] * 10
        with self.assertRaises(ValueError):
            cal.bootstrap_kappa_ci(h, list(h), alpha=10 ** 400)

    def test_huge_int_param_never_raises_overflow(self):
        for fn in (lambda: cal.gate(self._items(), threshold=-10 ** 400, resamples=200),
                   lambda: cal.gate(self._items(), threshold=10 ** 400, resamples=200),
                   lambda: cal.position_probe(self._items(), tol=-10 ** 400)):
            with self.assertRaises(ValueError):
                fn()

    def test_single_class_refused(self):
        v = cal.gate([("pass", "pass", 20 + i, i % 4) for i in range(40)], resamples=200)
        self.assertFalse(v.accepted)


if __name__ == "__main__":
    unittest.main()
