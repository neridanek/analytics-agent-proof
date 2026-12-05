"""Bootstrap intervals: percentile method, fixed seed, resampling whole items."""

import random

SEED = 7
RESAMPLES = 10000


def bootstrap_ci95(values, n=RESAMPLES, seed=SEED):
    """(mean, low, high) of the mean of `values` (one number per item), 95% percentile interval."""
    if not values:
        return None, None, None
    rng = random.Random(seed)
    k = len(values)
    means = sorted(sum(values[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return sum(values) / k, means[int(0.025 * n)], means[int(0.975 * n) - 1]


def paired_diff(retrieval, full):
    """Per-item difference of 0/1 correctness (retrieval minus full) and the counts of the four pair types."""
    d = [int(bool(a)) - int(bool(b)) for a, b in zip(retrieval, full, strict=True)]
    return d, {"both_correct": sum(a and b for a, b in zip(retrieval, full, strict=True)),
               "only_retrieval": d.count(1), "only_full": d.count(-1),
               "both_wrong": sum(not a and not b for a, b in zip(retrieval, full, strict=True))}  # fmt: skip
