"""Paired difference graph minus single agent, bootstrap over intents, and the non-inferiority verdict.

Both arms answer the same items in run j (the first phrasing of every intent). Per intent the difference is the mean over
runs of (graph correct - single correct); the interval resamples intents with replacement (10 000 resamples, seed 7, the
percentile method of eval_gate.stats). PASS when the lower bound of the 95% interval is above -MARGIN.
"""

import random
import tomllib
from pathlib import Path

SEED = 7
RESAMPLES = 10_000
MARGIN = 0.10  # non-inferiority margin, share points; pre-registered in docs/multi-agent-routing.md
PRICES = Path(__file__).with_name("prices.toml")


def per_intent_diff(single_runs, graph_runs, key="match"):
    """{intent: mean over runs of graph - single}; every run holds the same intents once each."""
    ids = sorted({i["id"] for i in single_runs[0]})
    out = {}
    for iid in ids:
        d = []
        for s, g in zip(single_runs, graph_runs, strict=True):
            a = [x for x in s if x["id"] == iid]
            b = [x for x in g if x["id"] == iid]
            d.append(sum(bool(x[key]) for x in b) / len(b) - sum(bool(x[key]) for x in a) / len(a))
        out[iid] = sum(d) / len(d)
    return out


def paired_ci(single_runs, graph_runs, seed=SEED, resamples=RESAMPLES, key="match"):
    d = list(per_intent_diff(single_runs, graph_runs, key).values())
    k = len(d)
    rng = random.Random(seed)
    vals = sorted(sum(d[rng.randrange(k)] for _ in range(k)) / k for _ in range(resamples))
    return {"mean": sum(d) / k, "lo": vals[int(0.025 * resamples)], "hi": vals[int(0.975 * resamples) - 1],
            "n_intents": k, "resamples": resamples, "seed": seed}  # fmt: skip


def verdict(ci, margin=MARGIN):
    return "PASS" if ci["lo"] > -margin else "FAIL"


def pair_counts(single_runs, graph_runs, key="match"):
    c = {"both_correct": 0, "only_graph": 0, "only_single": 0, "both_wrong": 0}
    for s, g in zip(single_runs, graph_runs, strict=True):
        by = {x["id"]: bool(x[key]) for x in s}
        for x in g:
            a, b = by[x["id"]], bool(x[key])
            c["both_correct" if a and b else "only_graph" if b else "only_single" if a else "both_wrong"] += 1
    return c


def usd(tokens, prices=None):
    """Price-list equivalent of {tag: {input_tokens, output_tokens}} in USD."""
    p = (prices or tomllib.loads(PRICES.read_text()))["models"]
    return sum(v["input_tokens"] * p[t]["input_usd_per_mtok"] + v["output_tokens"] * p[t]["output_usd_per_mtok"]
               for t, v in tokens.items()) / 1e6
