"""Calibration check for an automated grader against human labels. Standard library only.

A grader is accepted only when the lower bound of its kappa interval clears a threshold AND
no bias probe fails. Raw agreement is reported but never accepts.
"""
import math
import random
import statistics
from collections import namedtuple
from fractions import Fraction

LABELS = ("pass", "fail")
SCORES = (1, 2, 3, 4, 5)
POSITIONS = 4          # options A to D; the correct option sits at 0 to 3
KAPPA_MIN = 0.6        # accept only when the lower bound of the kappa interval is at or above this
RESAMPLES = 2000       # bootstrap resamples
BOOT_SEED = 20261126   # fixed bootstrap seed
ALPHA = 0.05           # two-sided 95 percent percentile interval
PROBE_TOL = 0.25       # a bias probe fails when its pass-rate gap is above this
MIN_CELL = 5           # a probe cell with fewer items is not evaluated
MIN_RESAMPLES = 100

Item = namedtuple("Item", "human grader length position")
Probe = namedtuple("Probe", "ok gap")
Verdict = namedtuple("Verdict", "accepted reasons n agreement kappa ci_low ci_high "
                                "length_gap position_gap threshold")


# ---------------------------------------------------------------- input checks

def _is_number(v):
    """True for a finite int or float. A huge int that cannot be a float counts as not finite."""
    if type(v) not in (int, float):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:
        return False


def validate_items(items):
    """Return a list of Item. Raise ValueError on anything outside the contract."""
    if type(items) not in (list, tuple):
        raise ValueError("items must be a list or tuple")
    if len(items) < 2:
        raise ValueError("need at least 2 items")
    out = []
    for i, it in enumerate(items):
        if not isinstance(it, tuple) or len(it) != 4:
            raise ValueError("item %d must be (human, grader, length, position)" % i)
        human, grader, length, position = it
        for name, v in (("human", human), ("grader", grader)):
            if type(v) is not str or v not in LABELS:
                raise ValueError("item %d: %s label must be one of %r" % (i, name, LABELS))
        if not _is_number(length) or length < 0:
            raise ValueError("item %d: length must be a finite number >= 0" % i)
        if type(position) is not int or not 0 <= position < POSITIONS:
            raise ValueError("item %d: position must be an int 0 to %d" % (i, POSITIONS - 1))
        out.append(Item(human, grader, length, position))
    return out


def _check_labels(human, grader):
    if type(human) not in (list, tuple) or type(grader) not in (list, tuple):
        raise ValueError("labels must be lists")
    if len(human) != len(grader) or len(human) < 1:
        raise ValueError("label lists must be non-empty and the same length")
    for v in list(human) + list(grader):
        if type(v) is not str or v not in LABELS:
            raise ValueError("label must be one of %r" % (LABELS,))


def _check_scores(human, grader):
    if type(human) not in (list, tuple) or type(grader) not in (list, tuple):
        raise ValueError("scores must be lists")
    if len(human) != len(grader) or len(human) < 2:
        raise ValueError("score lists must be the same length and hold at least 2 items")
    for v in list(human) + list(grader):
        if type(v) is not int or v not in SCORES:
            raise ValueError("score must be an int 1 to 5")


def _check_params(resamples, seed, alpha):
    if type(resamples) is not int or resamples < MIN_RESAMPLES:
        raise ValueError("resamples must be an int >= %d" % MIN_RESAMPLES)
    if type(seed) is not int:
        raise ValueError("seed must be an int")
    if not _is_number(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be a number strictly between 0 and 1")


def _check_tol(tol):
    if not _is_number(tol):
        raise ValueError("tol must be a finite number")


def _check_threshold(threshold):
    if not _is_number(threshold) or not -1 <= threshold <= 1:
        raise ValueError("threshold must be a finite number from -1 to 1")


# ---------------------------------------------------------------- metrics

def agreement(human, grader):
    """Raw agreement: matching labels divided by items."""
    _check_labels(human, grader)
    return sum(1 for h, g in zip(human, grader) if h == g) / len(human)


def confusion_matrix(human, grader):
    """Rows are the human label, columns the grader label, both in LABELS order."""
    _check_labels(human, grader)
    m = [[0, 0], [0, 0]]
    for h, g in zip(human, grader):
        m[LABELS.index(h)][LABELS.index(g)] += 1
    return m


def class_metrics(matrix):
    """Per-class (precision, recall). None where the denominator is zero."""
    out = {}
    for i, label in enumerate(LABELS):
        tp = matrix[i][i]
        grader_says = sum(matrix[r][i] for r in range(len(LABELS)))
        human_says = sum(matrix[i])
        out[label] = (tp / grader_says if grader_says else None,
                      tp / human_says if human_says else None)
    return out


def kappa_from_table(t):
    """Cohen's kappa = (po - pe) / (1 - pe), from a square count table. None when 1 - pe is 0.

    Integer form: n = total, trace = agreeing items, pe_num = sum of row total times column total,
    kappa = (n * trace - pe_num) / (n * n - pe_num).
    """
    k = len(t)
    rows = [sum(r) for r in t]
    cols = [sum(t[i][j] for i in range(k)) for j in range(k)]
    n = sum(rows)
    trace = sum(t[i][i] for i in range(k))
    pe_num = sum(r * c for r, c in zip(rows, cols))
    if n * n - pe_num == 0:
        return None
    return (n * trace - pe_num) / (n * n - pe_num)


def weighted_kappa_from_table(t):
    """Quadratic weighted kappa = 1 - observed squared gap / expected squared gap. None if 0."""
    k = len(t)
    rows = [sum(r) for r in t]
    cols = [sum(t[i][j] for i in range(k)) for j in range(k)]
    n = sum(rows)
    obs = sum((i - j) ** 2 * t[i][j] for i in range(k) for j in range(k))
    exp = sum((i - j) ** 2 * rows[i] * cols[j] for i in range(k) for j in range(k))
    if exp == 0:
        return None
    return 1 - n * obs / exp


def _table(codes, k):
    flat = [0] * (k * k)
    for c in codes:
        flat[c] += 1
    return [flat[i * k:(i + 1) * k] for i in range(k)]


def cohen_kappa(human, grader):
    _check_labels(human, grader)
    codes = [LABELS.index(h) * len(LABELS) + LABELS.index(g) for h, g in zip(human, grader)]
    return kappa_from_table(_table(codes, len(LABELS)))


def weighted_kappa(human, grader):
    _check_scores(human, grader)
    codes = [(h - 1) * len(SCORES) + (g - 1) for h, g in zip(human, grader)]
    return weighted_kappa_from_table(_table(codes, len(SCORES)))


def weighted_kappa_pairs(pairs):
    """weighted_kappa over a list of (human score, grader score) pairs."""
    if type(pairs) not in (list, tuple):
        raise ValueError("pairs must be a list")
    for p in pairs:
        if not isinstance(p, tuple) or len(p) != 2:
            raise ValueError("each pair must be (human score, grader score)")
    return weighted_kappa([p[0] for p in pairs], [p[1] for p in pairs])


# ---------------------------------------------------------------- bootstrap

def percentile_interval(values, alpha):
    """Percentile interval: sorted values at index floor(alpha/2 * B) and ceil((1 - alpha/2) * B) - 1."""
    s = sorted(values)
    b = len(s)
    lo = int(math.floor(round(alpha / 2 * b, 9)))
    hi = int(math.ceil(round((1 - alpha / 2) * b, 9))) - 1
    return s[lo], s[hi]


def _bootstrap(codes, k, stat, resamples, seed, alpha):
    """Resample items with replacement. A resample whose statistic is undefined scores -1.0,
    the lowest kappa there is, so it can never lift the lower bound."""
    _check_params(resamples, seed, alpha)
    rng = random.Random(seed)
    n = len(codes)
    values = []
    for _ in range(resamples):
        draw = rng.choices(codes, k=n)
        flat = [draw.count(c) for c in range(k * k)]
        v = stat([flat[i * k:(i + 1) * k] for i in range(k)])
        values.append(-1.0 if v is None else v)
    return percentile_interval(values, alpha)


def bootstrap_kappa_ci(human, grader, resamples=RESAMPLES, seed=BOOT_SEED, alpha=ALPHA):
    _check_labels(human, grader)
    codes = [LABELS.index(h) * len(LABELS) + LABELS.index(g) for h, g in zip(human, grader)]
    return _bootstrap(codes, len(LABELS), kappa_from_table, resamples, seed, alpha)


def bootstrap_weighted_kappa_ci(human, grader, resamples=RESAMPLES, seed=BOOT_SEED, alpha=ALPHA):
    _check_scores(human, grader)
    codes = [(h - 1) * len(SCORES) + (g - 1) for h, g in zip(human, grader)]
    return _bootstrap(codes, len(SCORES), weighted_kappa_from_table, resamples, seed, alpha)


# ---------------------------------------------------------------- bias probes

def _rate(cell):
    """Exact pass rate as a fraction of counts, so a gap of exactly 1/4 is not a float guess."""
    return Fraction(sum(1 for it in cell if it.grader == "pass"), len(cell))


def _verdict_of_gaps(gaps, tol):
    if not gaps:
        return Probe(False, None)  # nothing could be evaluated: fail closed
    gap = max(gaps)
    return Probe(not gap > Fraction(tol), float(gap))


def length_probe(items, tol=PROBE_TOL):
    """Within each human class, compare the grader pass rate of long and short answers.

    Long means above the median length. A class is skipped when either side has fewer than
    MIN_CELL items. The gap is the largest absolute difference over classes.
    """
    _check_tol(tol)
    items = validate_items(items)
    cut = statistics.median([it.length for it in items])
    gaps = []
    for label in LABELS:
        short = [it for it in items if it.human == label and it.length <= cut]
        long_ = [it for it in items if it.human == label and it.length > cut]
        if len(short) >= MIN_CELL and len(long_) >= MIN_CELL:
            gaps.append(abs(_rate(long_) - _rate(short)))
    return _verdict_of_gaps(gaps, tol)


def position_probe(items, tol=PROBE_TOL):
    """Within each human class, compare the grader pass rate across correct-option positions.

    A position with fewer than MIN_CELL items is skipped, a class needs two positions left.
    The gap is the largest (max rate - min rate) over classes.
    """
    _check_tol(tol)
    items = validate_items(items)
    gaps = []
    for label in LABELS:
        rates = []
        for pos in range(POSITIONS):
            cell = [it for it in items if it.human == label and it.position == pos]
            if len(cell) >= MIN_CELL:
                rates.append(_rate(cell))
        if len(rates) >= 2:
            gaps.append(max(rates) - min(rates))
    return _verdict_of_gaps(gaps, tol)


# ---------------------------------------------------------------- gate

def gate(items, threshold=KAPPA_MIN, resamples=RESAMPLES, seed=BOOT_SEED):
    """Accept only if the kappa interval lower bound is at or above threshold and no probe fails."""
    _check_threshold(threshold)
    _check_params(resamples, seed, ALPHA)
    items = validate_items(items)
    human = [it.human for it in items]
    grader = [it.grader for it in items]
    agree = agreement(human, grader)
    kappa = cohen_kappa(human, grader)
    reasons = []
    if kappa is None:
        lo = hi = None
        reasons.append("kappa_undefined")
    else:
        lo, hi = bootstrap_kappa_ci(human, grader, resamples, seed)
        if not lo >= threshold:
            reasons.append("kappa_lower_below_threshold")
    if len(set(human)) < 2:
        reasons.append("human_single_class")
    lp = length_probe(items)
    pp = position_probe(items)
    if not lp.ok:
        reasons.append("length_probe")
    if not pp.ok:
        reasons.append("position_probe")
    return Verdict(not reasons, tuple(reasons), len(items), agree, kappa, lo, hi,
                   lp.gap, pp.gap, threshold)
