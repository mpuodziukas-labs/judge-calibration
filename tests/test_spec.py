"""One or more tests per SPEC.md requirement. The requirement number is in the test name.

Run: python3 tests/test_spec.py
"""
import glob
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import calibration  # noqa: E402
import evaluate  # noqa: E402
import mutants  # noqa: E402
import scenarios  # noqa: E402

VERIFY = None
VERIFY_SECONDS = None
EXPECT_TOTAL = 18
EXPECT_MUTANTS = 24
LIBRARIES = ("calibration.py", "mutants.py", "scenarios.py", "hostile_cases.py")


def run_py(script, *args, env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-I", os.path.join(ROOT, script)] + list(args),
                          capture_output=True, text=True, timeout=300, env=env, cwd=ROOT)


def verify_once():
    global VERIFY, VERIFY_SECONDS
    if VERIFY is None:
        t0 = time.time()
        p = run_py("verify.py")
        VERIFY_SECONDS = time.time() - t0
        VERIFY = (p.returncode, p.stdout)
    return VERIFY


def check_scenario(sc, verdict):
    """The spec rule for one synthetic grader, written out independently of evaluate.py."""
    if verdict.accepted != sc.accepted:
        return False
    if sc.exact:
        return tuple(verdict.reasons) == tuple(sc.reasons)
    return all(r in verdict.reasons for r in sc.reasons)


class TestR8Graders(unittest.TestCase):
    def test_R8_six_graders_with_expected_verdicts(self):
        scs = scenarios.generate(scenarios.SEED)
        self.assertEqual([s.name for s in scs],
                         ["good", "lenient", "random", "length_biased", "position_biased", "too_few"])
        self.assertEqual([s.accepted for s in scs], [True, False, False, False, False, False])
        for sc in scs:
            v = calibration.gate(sc.items)
            self.assertTrue(check_scenario(sc, v), (sc.name, v))

    def test_R8_lenient_looks_accurate_but_has_low_kappa(self):
        sc = [s for s in scenarios.generate(scenarios.SEED) if s.name == "lenient"][0]
        v = calibration.gate(sc.items)
        self.assertGreaterEqual(v.agreement, 0.8)
        self.assertLess(v.kappa, calibration.KAPPA_MIN)

    def test_R8_too_few_has_point_kappa_above_threshold_but_wide_interval(self):
        sc = [s for s in scenarios.generate(scenarios.SEED) if s.name == "too_few"][0]
        v = calibration.gate(sc.items)
        self.assertGreaterEqual(v.kappa, calibration.KAPPA_MIN)
        self.assertLess(v.ci_low, calibration.KAPPA_MIN)

    def test_R8_generator_is_deterministic(self):
        a = scenarios.generate(scenarios.SEED)
        b = scenarios.generate(scenarios.SEED)
        c = scenarios.generate(scenarios.SEED + 1)
        self.assertEqual([s.items for s in a], [s.items for s in b])
        self.assertTrue(all(x.items != y.items for x, y in zip(a, c)))

    def test_R9_twenty_other_seeds_same_verdicts(self):
        bad = []
        for k in range(1, 21):
            for sc in scenarios.generate(scenarios.SEED + k):
                v = calibration.gate(sc.items)
                if not check_scenario(sc, v):
                    bad.append((scenarios.SEED + k, sc.name, v.reasons))
        self.assertEqual(bad, [])

    def test_R4_score_variant(self):
        good = scenarios.score_pairs(scenarios.SEED, "good")
        lenient = scenarios.score_pairs(scenarios.SEED, "lenient")
        lo_g, _ = calibration.bootstrap_weighted_kappa_ci([p[0] for p in good], [p[1] for p in good])
        lo_l, _ = calibration.bootstrap_weighted_kappa_ci([p[0] for p in lenient],
                                                          [p[1] for p in lenient])
        self.assertGreaterEqual(lo_g, calibration.KAPPA_MIN)
        self.assertLess(lo_l, calibration.KAPPA_MIN)


class TestR13Verify(unittest.TestCase):
    def test_R13_verify_exits_zero_and_ends_with_total(self):
        code, out = verify_once()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.rstrip("\n").splitlines()[-1], "VERIFY %d/%d" % (EXPECT_TOTAL, EXPECT_TOTAL))

    def test_R13_verify_runs_in_under_ninety_seconds(self):
        verify_once()
        self.assertLess(VERIFY_SECONDS, 90)

    def test_R13_zero_tests_is_a_failure(self):
        with tempfile.TemporaryDirectory(dir=os.path.join(ROOT, ".tmp") if os.path.isdir(
                os.path.join(ROOT, ".tmp")) else None) as d:
            empty = os.path.join(d, "test_empty.py")
            with open(empty, "w") as f:
                f.write("import unittest\n\nif __name__ == '__main__':\n    unittest.main()\n")
            r = evaluate.unit_check(os.path.join(ROOT, "calibration.py"), empty)
        self.assertFalse(r.ok)

    def test_R13_failing_test_file_is_a_failure(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "test_bad.py")
            with open(bad, "w") as f:
                f.write("import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                        "        self.assertTrue(False)\n\nif __name__ == '__main__':\n"
                        "    unittest.main()\n")
            r = evaluate.unit_check(os.path.join(ROOT, "calibration.py"), bad)
        self.assertFalse(r.ok)

    def test_R13_unknown_argument_prints_usage_and_exits_2(self):
        for script, args in (("verify.py", ["--bogus"]), ("verify.py", ["x"]),
                             ("evaluate.py", ["--bogus"]), ("evaluate.py", ["--table", "--bogus"])):
            p = run_py(script, *args)
            self.assertEqual(p.returncode, 2, (script, args))
            self.assertIn("usage", (p.stdout + p.stderr).lower())
            self.assertNotIn("Traceback", p.stdout + p.stderr)


class TestR13TestFiles(unittest.TestCase):
    """The test check of verify.py counts every test file, and CI runs every one."""

    def test_R13_test_files_are_all_but_the_spec_runner(self):
        found = {os.path.basename(f) for f in glob.glob(os.path.join(ROOT, "tests", "test_*.py"))}
        self.assertGreaterEqual(len(found), 3)
        self.assertEqual({os.path.basename(f) for f in evaluate.test_files()},
                         found - {"test_spec.py"})

    def test_R13_new_test_file_is_counted(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("test_a.py", "test_b.py", "test_spec.py", "helper.py"):
                with open(os.path.join(d, name), "w") as f:
                    f.write("x = 1\n")
            self.assertEqual([os.path.basename(f) for f in evaluate.test_files(d)],
                             ["test_a.py", "test_b.py"])

    def test_R13_one_failing_file_fails_the_check_and_no_files_fails(self):
        good = ("import unittest\n\nclass T(unittest.TestCase):\n    def test_x(self):\n"
                "        self.assertTrue(True)\n\nif __name__ == '__main__':\n    unittest.main()\n")
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(evaluate.unit_check(os.path.join(ROOT, "calibration.py"),
                                                 tests_dir=d).ok)
            with open(os.path.join(d, "test_good.py"), "w") as f:
                f.write(good)
            self.assertTrue(evaluate.unit_check(os.path.join(ROOT, "calibration.py"),
                                                tests_dir=d).ok)
            with open(os.path.join(d, "test_bad.py"), "w") as f:
                f.write(good.replace("assertTrue(True)", "assertTrue(False)"))
            self.assertFalse(evaluate.unit_check(os.path.join(ROOT, "calibration.py"),
                                                 tests_dir=d).ok)

    def test_R13_verify_reports_the_file_count(self):
        _, out = verify_once()
        self.assertIn("in %d files" % len(evaluate.test_files()), out)

    def test_R13_ci_runs_every_test_file_by_discovery(self):
        with open(os.path.join(ROOT, ".github", "workflows", "ci.yml")) as f:
            text = f.read()
        self.assertIn("unittest discover", text)
        self.assertIn("test_*.py", text)
        self.assertNotIn("python3 tests/test_", text)
        self.assertIn("verify.py", text)


class TestR15Libraries(unittest.TestCase):
    def test_R15_library_modules_have_no_command_line(self):
        for name in LIBRARIES:
            p = run_py(name, "--bogus")
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""), name)
            with open(os.path.join(ROOT, name)) as f:
                self.assertNotIn("__main__", f.read(), name)

    def test_R15_spec_names_the_only_commands(self):
        with open(os.path.join(ROOT, "SPEC.md")) as f:
            text = f.read()
        self.assertIn("Only `verify.py` and `evaluate.py` are commands", text)
        for name in LIBRARIES:
            self.assertIn("`%s`" % name, text)


class TestR12Mutants(unittest.TestCase):
    def test_R12_mutant_list(self):
        names = [m[0] for m in mutants.MUTANTS]
        self.assertEqual(len(names), EXPECT_MUTANTS)
        self.assertEqual(len(set(names)), EXPECT_MUTANTS)

    def test_R12_every_mutant_names_a_real_check(self):
        for name, _old, _new, expected in mutants.MUTANTS:
            self.assertIn(expected, evaluate.CHECK_NAMES, name)

    def test_R12_mutants_are_scored_on_every_check_verify_runs(self):
        path = os.path.join(ROOT, "calibration.py")
        mod = evaluate.load_module(path, "spec_probe")
        names = [r.name for r in evaluate.all_checks(mod, path)]
        for needed in ("generator_determinism", "seed_stability", "engine_tests"):
            self.assertIn(needed, names)
        self.assertEqual(sorted(names), sorted(evaluate.CHECK_NAMES))

    def test_R12_every_edit_changes_the_source_exactly_once(self):
        with open(os.path.join(ROOT, "calibration.py")) as f:
            src = f.read()
        for name, old, new, _expected in mutants.MUTANTS:
            self.assertEqual(src.count(old), 1, name)
            self.assertNotEqual(mutants.apply_edit(src, old, new), src, name)

    def test_R12_no_op_edit_is_refused(self):
        with self.assertRaises(ValueError):
            mutants.apply_edit("abc", "b", "b")

    def test_R12_verify_output_reports_control_and_all_killed(self):
        _, out = verify_once()
        self.assertIn("control copy: passes every check", out)
        self.assertIn("mutants killed %d/%d" % (EXPECT_MUTANTS, EXPECT_MUTANTS), out)
        self.assertEqual(out.count(": KILLED"), EXPECT_MUTANTS)
        self.assertNotIn("SURVIVED", out)


class TestR14Readme(unittest.TestCase):
    def readme(self):
        with open(os.path.join(ROOT, "README.md")) as f:
            return f.read()

    def test_R14_proves_line(self):
        lines = self.readme().splitlines()
        self.assertEqual(lines[0], "# judge-calibration")
        self.assertEqual(lines[1], "")
        self.assertTrue(lines[2].startswith("Proves: "))

    def test_R14_results_block_equals_verify_output(self):
        _, out = verify_once()
        text = self.readme()
        head = "## Results\n\n```\n"
        i = text.index(head) + len(head)
        j = text.index("\n```", i)
        self.assertEqual(text[i:j], out.rstrip("\n"))

    def test_R14_table_equals_evaluate_table(self):
        p = run_py("evaluate.py", "--table")
        self.assertEqual(p.returncode, 0, p.stderr)
        lines = self.readme().splitlines()
        i = lines.index("## Synthetic graders") + 2
        got = []
        while i < len(lines) and lines[i].startswith("|"):
            got.append(lines[i])
            i += 1
        self.assertEqual(got, p.stdout.rstrip("\n").splitlines())

    def test_R14_params_block_equals_evaluate_params(self):
        p = run_py("evaluate.py", "--params")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = self.readme()
        head = "## Parameters\n\n```\n"
        i = text.index(head) + len(head)
        j = text.index("\n```", i)
        self.assertEqual(text[i:j], p.stdout.rstrip("\n"))
        self.assertIn("resamples 2000", p.stdout)

    def test_R14_weights_are_quadratic_and_92_is_a_setting(self):
        text = self.readme()
        self.assertIn("weights are quadratic", text)
        p = run_py("evaluate.py", "--table")
        good_row = [ln for ln in p.stdout.splitlines() if ln.startswith("| good |")][0]
        measured = good_row.split("measured agreement ")[1].split(" ")[0].rstrip("|")
        for ln in text.splitlines():
            if "92 percent" in ln:
                self.assertTrue("generator setting" in ln, ln)
        self.assertIn("The 92 percent in the `good` row is the generator setting", text)
        self.assertIn("measured agreement on those 700 items is %s" % measured, text)

    def test_R14_spec_and_changelog_count_the_mutants(self):
        for name in ("SPEC.md", "CHANGELOG.md"):
            with open(os.path.join(ROOT, name)) as f:
                self.assertIn("%d mutants" % EXPECT_MUTANTS, f.read(), name)

    def test_R14_synthetic_said_once(self):
        self.assertEqual(self.readme().lower().count("synthetic"), 1 + self.readme().count(
            "## Synthetic graders"))

    def test_R14_states_what_was_not_measured(self):
        text = self.readme().lower()
        self.assertIn("no real model", text)
        self.assertIn("no real human", text)
        for topic in ("more than two raters", "free-text rubrics", "label noise"):
            self.assertIn(topic, text)

    def test_R14_has_required_sections(self):
        text = self.readme()
        for h in ("## Honesty Statement", "## Quickstart", "## Parameters", "## Synthetic graders",
                  "## Results", "## Limitations"):
            self.assertIn(h, text)

    def test_R14_no_marketing_words(self):
        text = self.readme().lower()
        halves = [("power", "ful"), ("ro", "bust"), ("seam", "less"), ("blaz", "ing"),
                  ("cutting", "-edge"), ("world", "-class"), ("best", "-in-class"),
                  ("enterprise", "-grade"), ("production", "-grade"), ("state-of", "-the-art"),
                  ("revolution", "ary"), ("lever", "age"), ("game", "-chang")]
        for w in ("".join(h) for h in halves):
            self.assertNotIn(w, text)


def _repo_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", ".tmp", "__pycache__")]
        for f in files:
            yield os.path.join(base, f)


class TestRepoHygiene(unittest.TestCase):
    def test_R14_every_file_is_ascii(self):
        seen = 0
        for path in _repo_files():
            with open(path, "rb") as fh:
                data = fh.read()
            seen += 1
            try:
                data.decode("ascii")
            except UnicodeDecodeError as exc:
                self.fail("non-ASCII byte in %s: %s" % (path, exc))
        self.assertGreater(seen, 10)

    def test_no_internal_names_in_repo(self):
        banned = ["obs" + "idian", "ic" + "m/", "dewater" + "mark", "fab" + "le", "op" + "us",
                  "son" + "net", "hai" + "ku", "cla" + "ude", "anthr" + "opic", "/Us" + "ers/",
                  "mich" + "ael", "puo" + "dz", "co-auth" + "ored", "~" + "/.", "/pri" + "vate/", "/tm" + "p/"]
        seen = 0
        for path in _repo_files():
            with open(path, errors="replace") as fh:
                text = fh.read().lower()
            seen += 1
            for b in banned:
                self.assertNotIn(b.lower(), text, (path, b))
        self.assertGreater(seen, 10)

    def test_R14_required_files_exist(self):
        for f in ("README.md", "SPEC.md", "CHANGELOG.md", "LICENSE", ".gitignore", "verify.py",
                  "mutants.py", "calibration.py", "scenarios.py", "evaluate.py",
                  "tests/test_engine.py", "tests/test_spec.py", ".github/workflows/ci.yml"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, f)), f)


if __name__ == "__main__":
    unittest.main(verbosity=1)
