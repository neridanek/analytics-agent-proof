"""Statistics: accuracy per run, bootstrap over intents, spread across runs, Wilson bounds. Standard library only."""

import math
import random
import statistics
from collections import defaultdict

SEED = 7
RESAMPLES = 10_000
Z95 = 1.959964


def run_accuracy(items, key="match"):
    return sum(bool(i[key]) for i in items) / len(items)


def _per_intent(runs, key="match"):
    """{intent: ([correct per run], n phrasings per run)}; every run must contain the intent."""
    ids = sorted({i["id"] for items in runs for i in items})
    out = {}
    for iid in ids:
        c, n = [], []
        for items in runs:
            sel = [i for i in items if i["id"] == iid]
            c.append(sum(bool(i[key]) for i in sel))
            n.append(len(sel))
        out[iid] = (c, n)
    return out


def bootstrap(runs, seed=SEED, resamples=RESAMPLES, key="match"):
    """Mean accuracy over runs and its 95% percentile interval, resampling intents with replacement.

    `runs` is a list of item lists (one per run). Each resample draws the intents with replacement and recomputes
    every run's accuracy on the drawn intents; the statistic is the mean of those accuracies.
    """
    per = _per_intent(runs, key)
    ids = list(per)
    k, r = len(ids), len(runs)
    cs = [[per[i][0][j] for i in ids] for j in range(r)]
    ns = [[per[i][1][j] for i in ids] for j in range(r)]
    point = statistics.fmean(sum(cs[j]) / sum(ns[j]) for j in range(r))
    rng = random.Random(seed)
    vals = []
    for _ in range(resamples):
        idx = rng.choices(range(k), k=k)
        accs = []
        for j in range(r):
            n = sum(ns[j][i] for i in idx)
            accs.append(sum(cs[j][i] for i in idx) / n if n else 0.0)
        vals.append(sum(accs) / r)
    vals.sort()
    lo, hi = vals[int(0.025 * resamples)], vals[int(0.975 * resamples) - 1]
    return {"mean": point, "lo": lo, "hi": hi, "n_intents": k, "resamples": resamples, "seed": seed}


def spread(runs, key="match"):
    accs = [run_accuracy(items, key) for items in runs]
    return {"runs": len(accs), "accuracies": accs, "min": min(accs), "max": max(accs),
            "std": statistics.stdev(accs) if len(accs) > 1 else None}  # fmt: skip


def by_tag(runs, key="match"):
    tot = defaultdict(lambda: [0, 0])
    for items in runs:
        for i in items:
            for t in i["tags"]:
                tot[t][0] += bool(i[key])
                tot[t][1] += 1
    return {t: {"accuracy": c / n, "n": n} for t, (c, n) in sorted(tot.items())}


def wilson(k, n, z=Z95):
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, mid - half), min(1.0, mid + half)
