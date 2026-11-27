"""Hostile-input cases shared by tests/test_engine.py and the hostile_inputs check.

Each case is (name, kind, fn). fn takes the engine module.
kind "raises": fn must raise ValueError (and nothing else).
kind "refuses": fn returns a verdict, and the verdict must not be accepted.
"""

NAN = float("nan")
INF = float("inf")


def _good(n=40):
    """A clean, balanced set of n items with perfect agreement and varied metadata."""
    out = []
    for i in range(n):
        label = "pass" if i % 2 == 0 else "fail"
        out.append((label, label, 20 + (i * 37) % 300, i % 4))
    return out


def _with(index, field, value, n=40):
    items = [list(x) for x in _good(n)]
    items[index][field] = value
    return [tuple(x) for x in items]


def _gate(items, **kw):
    return lambda cal: cal.gate(items, resamples=200, **kw)


CASES = []


def _add(name, kind, fn):
    CASES.append((name, kind, fn))


# --- item containers
_add("empty_set", "raises", _gate([]))
_add("one_item", "raises", _gate([("pass", "pass", 100, 0)]))
_add("items_none", "raises", _gate(None))
_add("items_string", "raises", _gate("abcdef"))
_add("items_dict", "raises", _gate({"a": 1, "b": 2}))
_add("items_generator", "raises", lambda cal: cal.gate((x for x in _good()), resamples=200))
_add("item_three_fields", "raises", _gate(_good()[:-1] + [("pass", "pass", 10)]))
_add("item_is_dict", "raises", _gate(_good()[:-1] + [{"human": "pass"}]))
_add("item_is_none", "raises", _gate(_good()[:-1] + [None]))

# --- labels outside the allowed set, bool, null
for _who, _idx in (("human", 0), ("grader", 1)):
    for _name, _val in (("unknown_word", "maybe"), ("upper_case", "PASS"), ("empty_string", ""),
                        ("bool_true", True), ("bool_false", False), ("null", None),
                        ("int_one", 1), ("nan", NAN), ("padded", "pass ")):
        _add("%s_label_%s" % (_who, _name), "raises", _gate(_with(3, _idx, _val)))

# --- metadata
for _name, _val in (("nan", NAN), ("inf", INF), ("negative", -1.0), ("bool", True), ("null", None),
                    ("string", "long")):
    _add("length_%s" % _name, "raises", _gate(_with(5, 2, _val)))
for _name, _val in (("four", 4), ("negative", -1), ("bool", True), ("float", 1.0), ("null", None),
                    ("string", "A")):
    _add("position_%s" % _name, "raises", _gate(_with(5, 3, _val)))

# --- scores 1 to 5
_PAIRS = [(1, 1), (2, 2), (3, 3), (4, 5), (5, 5), (2, 3)]


def _score(index, which, value):
    pairs = [list(p) for p in _PAIRS]
    pairs[index][which] = value
    return [tuple(p) for p in pairs]


for _who, _w in (("human", 0), ("grader", 1)):
    for _name, _val in (("nan", NAN), ("inf", INF), ("zero", 0), ("six", 6), ("bool", True),
                        ("null", None), ("float", 3.0), ("string", "3")):
        _add("%s_score_%s" % (_who, _name), "raises",
             (lambda p: lambda cal: cal.weighted_kappa_pairs(p))(_score(2, _w, _val)))
_add("scores_empty", "raises", lambda cal: cal.weighted_kappa_pairs([]))
_add("scores_one_pair", "raises", lambda cal: cal.weighted_kappa_pairs([(3, 3)]))
_add("scores_none", "raises", lambda cal: cal.weighted_kappa_pairs(None))
_add("scores_triple", "raises", lambda cal: cal.weighted_kappa_pairs(_PAIRS[:-1] + [(1, 2, 3)]))

# --- parameters
for _name, _val in (("nan", NAN), ("bool", True), ("null", None), ("above_one", 1.5),
                    ("string", "0.6")):
    _add("threshold_%s" % _name, "raises", _gate(_good(), threshold=_val))
for _name, _val in (("zero", 0), ("bool", True), ("float", 500.0), ("small", 99)):
    _add("resamples_%s" % _name, "raises", lambda cal, v=_val: cal.gate(_good(), resamples=v))
for _name, _val in (("zero", 0.0), ("one", 1.0), ("nan", NAN)):
    _add("alpha_%s" % _name, "raises",
         lambda cal, v=_val: cal.bootstrap_kappa_ci(["pass", "fail"] * 10, ["pass", "fail"] * 10,
                                                    alpha=v))
_add("length_huge_int", "raises", _gate(_with(5, 2, 10 ** 400)))
_add("threshold_huge_int", "raises", _gate(_good(), threshold=10 ** 400))
_add("alpha_huge_int", "raises",
     lambda cal: cal.bootstrap_kappa_ci(["pass", "fail"] * 10, ["pass", "fail"] * 10,
                                        alpha=10 ** 400))
for _probe in ("length_probe", "position_probe"):
    for _name, _val in (("nan", NAN), ("inf", INF), ("huge_int", 10 ** 400)):
        _add("%s_tol_%s" % (_probe, _name), "raises",
             (lambda p, v: lambda cal: getattr(cal, p)(_good(), tol=v))(_probe, _val))
_add("kappa_length_mismatch", "raises", lambda cal: cal.cohen_kappa(["pass", "fail"], ["pass"]))
_add("kappa_empty", "raises", lambda cal: cal.cohen_kappa([], []))

# --- quiet refusals: defined input, must never pass
_add("all_pass_both", "refuses", _gate([("pass", "pass", 20 + i, i % 4) for i in range(40)]))
_add("all_fail_both", "refuses", _gate([("fail", "fail", 20 + i, i % 4) for i in range(40)]))
_add("human_all_pass_grader_mixed", "refuses",
     _gate([("pass", "pass" if i % 2 else "fail", 20 + i, i % 4) for i in range(40)]))
_add("human_all_fail_grader_mixed", "refuses",
     _gate([("fail", "pass" if i % 2 else "fail", 20 + i, i % 4) for i in range(40)]))
_add("grader_constant_pass", "refuses",
     _gate([("pass" if i % 2 else "fail", "pass", 20 + i, i % 4) for i in range(40)]))
_add("two_items_perfect", "refuses", _gate([("pass", "pass", 10, 0), ("fail", "fail", 20, 1)]))
_add("three_items_perfect", "refuses",
     _gate([("pass", "pass", 10, 0), ("fail", "fail", 20, 1), ("pass", "pass", 30, 2)]))
_add("all_lengths_equal", "refuses", _gate([(h, g, 50, p) for h, g, _l, p in _good()]))
_add("all_positions_equal", "refuses", _gate([(h, g, l, 2) for h, g, l, _p in _good()]))
_add("all_disagree", "refuses",
     _gate([("pass" if i % 2 else "fail", "fail" if i % 2 else "pass", 20 + i, i % 4)
            for i in range(40)]))


def run_case(cal, case):
    """Return (ok, detail). A raw traceback, a wrong exception type or a pass is not ok."""
    name, kind, fn = case
    try:
        out = fn(cal)
    except ValueError:
        return (kind == "raises"), "ValueError"
    except Exception as exc:  # any other exception type is a defect
        return False, "unexpected %s" % type(exc).__name__
    if kind == "raises":
        return False, "no error"
    return (not out.accepted), ("accepted" if out.accepted else "refused")
