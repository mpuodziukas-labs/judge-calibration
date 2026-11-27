"""One command: /usr/bin/python3 -I verify.py

Prints each check, the mutation self-check, then `VERIFY N/N`. Exits 1 on any miss, 2 on a bad
argument. Set JC_ENGINE to a file path to verify a different engine copy.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import evaluate  # noqa: E402
import mutants  # noqa: E402


def main(argv=None):
    if argv:
        print("usage: verify.py (takes no arguments)", file=sys.stderr)
        return 2
    path = os.environ.get("JC_ENGINE") or os.path.join(HERE, "calibration.py")
    cal = evaluate.load_module(path)
    results = evaluate.all_checks(cal, path)
    total = len(results) + 1
    for r in results:
        print(evaluate.format_line(r))
    passed = sum(1 for r in results if r.ok)

    report = mutants.run(os.path.join(HERE, ".tmp", "mutants"), path)
    print("control copy: %s" % ("passes every check" if report.control_ok
                                else "FAILS " + ",".join(report.control_failing)))
    for m in report.mutants:
        print("mutant %s: %s (must fail %s; failed %s)" % (
            m.name, "KILLED" if m.killed else "SURVIVED", m.expected,
            ",".join(m.failing) or "none"))
    killed = sum(1 for m in report.mutants if m.killed)
    print("mutants killed %d/%d" % (killed, len(report.mutants)))
    if report.control_ok and killed == len(report.mutants):
        passed += 1

    print("VERIFY %d/%d" % (passed, total))
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
