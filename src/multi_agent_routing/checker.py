"""The checker node: deterministic sanity checks on an executed result, no model call.

Rules (fixed in docs/multi-agent-routing.md before the runs): empty result; result cut by the row cap; a column named like
a fraction metric of semantics/metrics.yml outside its range (or any column named *pct, *percent, *rate, *share, *ratio,
*attainment with a value above 10 or below -1: a percentage written as 40 instead of 0.4); a single text or date key column
with a repeated value (a join that fanned out the grain). Returns the list of findings; empty list = pass.
"""

TIGHT = {"return_rate": (0.0, 1.0), "gross_margin_pct": (-1.0, 1.0)}  # from the metric definitions (fractions)
LOOSE = (-1.0, 10.0)
RATIO_WORDS = ("pct", "percent", "rate", "share", "ratio", "attainment")


def _num(v):
    try:
        return None if isinstance(v, bool) or v is None else float(v)
    except (TypeError, ValueError):
        return None


def findings(result, fraction_metrics=()):
    out = []
    if result["row_count"] == 0:
        return ["the result is empty (check filters, joins and dates)"]
    if result["truncated"]:
        out.append("the result was cut by the row cap (aggregate or filter)")
    cols = [str(c).lower() for c in result["columns"]]
    for j, name in enumerate(cols):
        lo, hi = LOOSE
        if name in TIGHT:
            lo, hi = TIGHT[name]
        elif name in fraction_metrics or (any(w in name for w in RATIO_WORDS) and "usd_rate" not in name):
            pass
        else:
            continue
        vals = [x for x in (_num(r[j]) for r in result["rows"]) if x is not None]
        if vals and (min(vals) < lo or max(vals) > hi):
            out.append(f"column {name} has values outside [{lo}, {hi}] (units: fractions, not percentages)")
    text_cols = [j for j in range(len(cols)) if all(_num(r[j]) is None and r[j] is not None for r in result["rows"])]
    if len(text_cols) == 1 and result["row_count"] > 1:
        keys = [str(r[text_cols[0]]) for r in result["rows"]]
        if len(set(keys)) < len(keys):
            out.append(f"column {cols[text_cols[0]]} repeats a value (the grain of the result is finer than its key)")
    return out
