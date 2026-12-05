"""The quality gate: threshold from the calibration runs, verdicts for candidate runs, replay for CI.

threshold = lower bound of the 95% interval of the calibration runs - MARGIN_PP (pre-registered in docs/eval-gate.md).
`results/eval-gate/threshold.json` is written once, from the calibration runs only, and only while no candidate run
exists; candidate runs are refused to run without it. CI replays the recordings of the candidates: it exits 1 when the
reference candidate falls below the threshold, when the degraded candidate is NOT rejected, or when any recording is
missing (a changed prompt or graph changes the recording keys).
"""

import json
from pathlib import Path

from aap import ROOT, llm
from eval_gate import runner, stats

MARGIN_PP = 2.0
CALIBRATION = ("haiku-ref-1", "haiku-ref-2")
REFERENCE = "haiku-ref-3"
DESCRIPTIONS_ONLY = "haiku-degraded-1"  # first degraded candidate: not rejected, reported
DEGRADED = "haiku-degraded-2"  # second degraded candidate: the one the gate must reject


def threshold_path(root=ROOT):
    return Path(root) / "results" / runner.MODULE / "threshold.json"


def load_threshold(root=ROOT):
    p = threshold_path(root)
    if not p.is_file():
        raise FileNotFoundError("results/eval-gate/threshold.json is missing: no gated run before the threshold is committed")
    return json.loads(p.read_text())


def compute_threshold(runs_items, margin_pp=MARGIN_PP, key="match"):
    ci = stats.bootstrap(runs_items, key=key)
    return {"lower95": ci["lo"], "mean": ci["mean"], "upper95": ci["hi"], "margin_pp": margin_pp,
            "threshold": ci["lo"] - margin_pp / 100, "resamples": ci["resamples"], "seed": ci["seed"]}  # fmt: skip


def write_threshold(root=ROOT):
    for c in (REFERENCE, DEGRADED):
        if (runner.runs_dir(root) / f"{c}.json").exists() or llm.recordings_dir(runner.MODULE, root).joinpath(f"{c}.jsonl").exists():
            raise RuntimeError(f"candidate run {c} already exists: the threshold must be written before it")
    docs = [runner.load_run(n, root) for n in CALIBRATION]
    t = compute_threshold([d["items"] for d in docs])
    t = {**t, "computed_from": list(CALIBRATION), "n_intents_per_run": len(docs[0]["items"])}
    p = threshold_path(root)
    if p.exists():
        raise RuntimeError("threshold.json exists and is never rewritten")
    p.write_text(json.dumps(t, indent=1, sort_keys=True) + "\n")
    return t


def verdict(accuracy, threshold):
    return {"accuracy": accuracy, "threshold": threshold, "pass": accuracy >= threshold}


def replay(name, db, root=ROOT):
    """Accuracy of a candidate from its recordings only (recorded mode, no model)."""
    doc = runner.run_config(name, db, root=root, env={"AAP_LLM": "recorded"}, write=False)
    return doc


def ci_gate(db, root=ROOT):
    """(exit code, lines). 0 only when the reference passes and the degraded prompt is rejected."""
    out = []
    try:
        thr = load_threshold(root)["threshold"]
        ref, deg = replay(REFERENCE, db, root), replay(DEGRADED, db, root)
        desc = replay(DESCRIPTIONS_ONLY, db, root)
    except (llm.RecordingMissing, FileNotFoundError) as e:
        return 1, [f"gate FAIL (missing recording or threshold): {e}"]
    v_ref, v_deg = verdict(ref["accuracy"], thr), verdict(deg["accuracy"], thr)
    out.append(f"threshold {thr:.4f}")
    out.append(f"reference {REFERENCE}: accuracy {ref['accuracy']:.4f} -> {'PASS' if v_ref['pass'] else 'FAIL'}")
    out.append(f"degraded {DEGRADED}: accuracy {deg['accuracy']:.4f} -> {'rejected' if not v_deg['pass'] else 'ACCEPTED (gate does not reject it)'}")
    out.append(f"descriptions-only {DESCRIPTIONS_ONLY}: accuracy {desc['accuracy']:.4f} -> "
               f"{'rejected' if desc['accuracy'] < thr else 'accepted (reported, not required)'}")
    stored = runner.load_run(REFERENCE, root)["accuracy"]
    if abs(stored - ref["accuracy"]) > 1e-12:
        out.append(f"replay accuracy {ref['accuracy']} differs from stored {stored}: warehouse or scorer changed")
        return 1, out
    return (0 if v_ref["pass"] and not v_deg["pass"] else 1), out
