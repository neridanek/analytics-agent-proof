"""The module card: results/eval-gate/card.{json,md}, written only through aap.card.write."""

import json
import subprocess

from aap import ROOT, card
from eval_gate import gate, judge, runner, stats

RES = ROOT / "results" / "eval-gate"
LK = "match_posthoc_lenient"  # post-hoc lenient score field, see docs/eval-gate.md Addendum D


def _runs(tag, root):
    names = [n for n, c in runner.CONFIGS.items() if c.tag == tag and (runner.runs_dir(root) / f"{n}.json").is_file()]
    return names, [runner.load_run(n, root) for n in names]


def _calls_used(root):
    p = root / "results" / "eval-gate" / "budget.jsonl"
    lines = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    return sum(1 for x in lines if x["event"] == "result" and x.get("calls") == 1)


def build_card(root=ROOT):
    rows = []

    def add(metric, value, unit, source, label, note=None, status="own-code"):
        r = {"metric": metric, "value": value, "unit": unit, "source": source, "status": status, "label": label}
        if note:
            r["note"] = note
        rows.append(r)

    models, cli = [], subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    bench = json.loads((root / "results" / "sql-agent" / "llama-bench.json").read_text())
    ran = []
    for tag in runner.MODEL_TAGS:
        names, docs = _runs(tag, root)
        if not docs:
            continue
        label = docs[0]["label"]
        ran += [d["ran_at"] for d in docs]
        items = [d["items"] for d in docs]
        ci, sp, tags = stats.bootstrap(items), stats.spread(items), stats.by_tag(items)
        src = "runs/" + ",".join(f"{n}.json" for n in names)
        n_items = len(items[0])
        add(f"accuracy_ci95_{tag}", round(ci["mean"], 4), "share", src, label,
            f"mean accuracy over {len(docs)} run(s), 95% percentile bootstrap [{ci['lo']:.4f}, {ci['hi']:.4f}] resampling "
            f"{ci['n_intents']} intents ({ci['resamples']} resamples, seed {ci['seed']}); {n_items} phrasings per run")  # fmt: skip
        add(f"ci95_lower_{tag}", round(ci["lo"], 4), "share", src, label)
        add(f"ci95_upper_{tag}", round(ci["hi"], 4), "share", src, label)
        add(f"runs_{tag}", len(docs), "runs", src, label)
        add(f"run_accuracy_min_{tag}", round(sp["min"], 4), "share", src, label)
        add(f"run_accuracy_max_{tag}", round(sp["max"], 4), "share", src, label)
        add(f"run_accuracy_std_{tag}", None if sp["std"] is None else round(sp["std"], 4), "share", src, label,
            "sample standard deviation across runs" if sp["std"] is not None else "n/a: one run")
        for t, v in tags.items():
            add(f"accuracy_tag_{t}_{tag}", round(v["accuracy"], 4), "share", src, label,
                f"{v['n']} phrasing-runs with this tag")  # fmt: skip
        cl, spl, tagsl = stats.bootstrap(items, key=LK), stats.spread(items, key=LK), stats.by_tag(items, key=LK)
        note_l = ("POST-HOC lenient scorer (docs/eval-gate.md Addendum D), not the registered rule: " if tag == "haiku" else "")
        add(f"accuracy_lenient_ci95_{tag}", round(cl["mean"], 4), "share", src, label,
            f"{note_l}mean accuracy over {len(docs)} run(s) with the lenient reading (one row, several columns allowed when "
            f"exactly one cell is the truth and no other cell is a number), 95% percentile bootstrap [{cl['lo']:.4f}, "
            f"{cl['hi']:.4f}] resampling {cl['n_intents']} intents; strict stays the registered result above")  # fmt: skip
        add(f"ci95_lower_lenient_{tag}", round(cl["lo"], 4), "share", src, label)
        add(f"ci95_upper_lenient_{tag}", round(cl["hi"], 4), "share", src, label)
        add(f"run_accuracy_min_lenient_{tag}", round(spl["min"], 4), "share", src, label)
        add(f"run_accuracy_max_lenient_{tag}", round(spl["max"], 4), "share", src, label)
        for t, v in tagsl.items():
            add(f"accuracy_tag_{t}_lenient_{tag}", round(v["accuracy"], 4), "share", src, label,
                f"post-hoc lenient; {v['n']} phrasing-runs with this tag")  # fmt: skip
        cfg = runner.CONFIGS[names[0]]
        if cfg.model.backend == "llamacpp":
            models.append({"backend": "llamacpp", "model": bench["gguf"], "version": bench["gguf_sha256"],
                           "params": {**cfg.model.base_params, "seed": "run number 1..3", "ctx": 8192}})  # fmt: skip
        else:
            models.append({"backend": "claude-cli", "model": cfg.model.model,
                           "version": f"alias, resolved by the CLI on the run date; {cli}", "params": {
                               "tools": "none", "strict_mcp_config": True, "json_schema": True}})  # fmt: skip
    deg = runner.load_run(gate.DEGRADED, root)
    ref = runner.load_run(gate.REFERENCE, root)
    thr = gate.load_threshold(root)
    v_ref, v_deg = gate.verdict(ref["accuracy"], thr["threshold"]), gate.verdict(deg["accuracy"], thr["threshold"])
    add("gate_threshold", round(thr["threshold"], 4), "share", "threshold.json", "recorded",
        f"lower bound {thr['lower95']:.4f} of the calibration runs {thr['computed_from']} minus {thr['margin_pp']} pp; "
        "committed before the candidate runs")  # fmt: skip
    add("gate_margin_pp", thr["margin_pp"], "pp", "threshold.json", "recorded", "pre-registered in docs/eval-gate.md")
    add("accuracy_candidate_reference_haiku", round(ref["accuracy"], 4), "share", f"runs/{gate.REFERENCE}.json",
        ref["label"], "single run, candidate of the gate (reference prompt)")  # fmt: skip
    desc = runner.load_run(gate.DESCRIPTIONS_ONLY, root)
    add("accuracy_candidate_degraded_haiku", round(deg["accuracy"], 4), "share", f"runs/{gate.DEGRADED}.json",
        deg["label"], f"single run on the first phrasing of each intent (n={deg['n']}), candidate of the gate (schema block "
        "with table names only: no columns, descriptions or metric definitions)")  # fmt: skip
    add("accuracy_candidate_descriptions_only_haiku", round(desc["accuracy"], 4), "share",
        f"runs/{gate.DESCRIPTIONS_ONLY}.json", desc["label"],
        "single run, first degraded candidate (descriptions and metric definitions removed); above the threshold")  # fmt: skip
    add("gate_rejects_descriptions_only", desc["accuracy"] < thr["threshold"], "bool",
        f"runs/{gate.DESCRIPTIONS_ONLY}.json", "recorded",
        "false: the gate with margin 2 pp does not catch a loss of about 8 pp at 66 intents; reported, see docs/eval-gate.md "
        "addendum A")  # fmt: skip
    add("gate_accepts_reference", v_ref["pass"], "bool", f"runs/{gate.REFERENCE}.json", "recorded",
        "replayed from recordings/eval-gate/ by `make eval-gate-ci`; a replay, not a model measurement")  # fmt: skip
    add("gate_rejects_degraded", not v_deg["pass"], "bool", f"runs/{gate.DEGRADED}.json", "recorded",
        "replayed from recordings/eval-gate/ by `make eval-gate-ci`; a replay, not a model measurement")  # fmt: skip
    cal = [runner.load_run(n, root)["items"] for n in gate.CALIBRATION]
    thr_l = gate.compute_threshold(cal, key=LK)
    acc_l = {n: stats.run_accuracy(runner.load_run(n, root)["items"], LK)
             for n in (gate.REFERENCE, gate.DEGRADED, gate.DESCRIPTIONS_ONLY)}  # fmt: skip
    nl = "POST-HOC lenient scorer; "
    add("gate_threshold_lenient", round(thr_l["threshold"], 4), "share", "runs/haiku-ref-1.json,haiku-ref-2.json", "recorded",
        f"{nl}same rule as the registered threshold (95% bootstrap lower bound {thr_l['lower95']:.4f} minus "
        f"{thr_l['margin_pp']} pp) recomputed on the lenient scores of the calibration runs; the registered threshold "
        "stays the one CI uses")  # fmt: skip
    add("accuracy_candidate_reference_lenient_haiku", round(acc_l[gate.REFERENCE], 4), "share",
        f"runs/{gate.REFERENCE}.json", ref["label"], f"{nl}single run")  # fmt: skip
    add("accuracy_candidate_degraded_lenient_haiku", round(acc_l[gate.DEGRADED], 4), "share",
        f"runs/{gate.DEGRADED}.json", deg["label"], f"{nl}single run, first phrasing, n={deg['n']}")  # fmt: skip
    add("accuracy_candidate_descriptions_only_lenient_haiku", round(acc_l[gate.DESCRIPTIONS_ONLY], 4), "share",
        f"runs/{gate.DESCRIPTIONS_ONLY}.json", desc["label"], f"{nl}single run")  # fmt: skip
    add("gate_accepts_reference_lenient", acc_l[gate.REFERENCE] >= thr_l["threshold"], "bool",
        f"runs/{gate.REFERENCE}.json", "recorded", f"{nl}against the lenient threshold")  # fmt: skip
    add("gate_rejects_degraded_lenient", acc_l[gate.DEGRADED] < thr_l["threshold"], "bool",
        f"runs/{gate.DEGRADED}.json", "recorded", f"{nl}against the lenient threshold")  # fmt: skip
    add("gate_rejects_descriptions_only_lenient", acc_l[gate.DESCRIPTIONS_ONLY] < thr_l["threshold"], "bool",
        f"runs/{gate.DESCRIPTIONS_ONLY}.json", "recorded", f"{nl}against the lenient threshold")  # fmt: skip
    jt = json.loads((root / "results" / "eval-gate" / "judge-test.json").read_text())
    jd = json.loads((root / "results" / "eval-gate" / "judge-dev.json").read_text())
    r = judge.rates(jt["judged"])
    rd = judge.rates(jd["judged"])
    ok, rule = judge.can_gate(r)
    jl = "real-claude-subscription"
    add("judge_tpr_claude", round(r["tpr"], 4), "share", "judge-test.json", jl,
        f"test split, Wilson 95% [{r['tpr_lo']:.4f}, {r['tpr_hi']:.4f}], {r['tp']}/{r['tp'] + r['fn']} correct answers accepted")  # fmt: skip
    add("judge_tnr_claude", round(r["tnr"], 4), "share", "judge-test.json", jl,
        f"test split, Wilson 95% [{r['tnr_lo']:.4f}, {r['tnr_hi']:.4f}], {r['tn']}/{r['tn'] + r['fp']} wrong answers rejected")  # fmt: skip
    add("judge_tpr_lower_wilson_claude", round(r["tpr_lo"], 4), "share", "judge-test.json", jl)
    add("judge_tnr_lower_wilson_claude", round(r["tnr_lo"], 4), "share", "judge-test.json", jl)
    add("judge_tpr_dev_claude", round(rd["tpr"], 4), "share", "judge-dev.json", jl, f"dev split, n={rd['n']}, parse check only")
    add("judge_tnr_dev_claude", round(rd["tnr"], 4), "share", "judge-dev.json", jl, f"dev split, n={rd['n']}, parse check only")
    add("judge_unparsed_test", r["unparsed"], "verdicts", "judge-test.json", jl, "counted as incorrect")
    add("judge_can_gate", ok, "bool", "judge-test.json", jl,
        f"rule {rule}: Wilson lower bound of TNR {r['tnr_lo']:.4f} against the floor {judge.TNR_FLOOR}")  # fmt: skip
    add("judge_can_gate_rule", rule, "rule", "judge-test.json", jl)
    rl = judge.rates(judge.relabel(jt["judged"], LK, root))
    ok_l, rule_l = judge.can_gate(rl)
    nj = f"POST-HOC: the same {rl['n']} judged answers and verdicts as the test split above, calibration label from the lenient scorer; "
    add("judge_tpr_lenient_claude", round(rl["tpr"], 4), "share", "judge-test.json", jl,
        f"{nj}Wilson 95% [{rl['tpr_lo']:.4f}, {rl['tpr_hi']:.4f}], {rl['tp']}/{rl['tp'] + rl['fn']} correct answers accepted")  # fmt: skip
    add("judge_tnr_lenient_claude", round(rl["tnr"], 4), "share", "judge-test.json", jl,
        f"{nj}Wilson 95% [{rl['tnr_lo']:.4f}, {rl['tnr_hi']:.4f}], {rl['tn']}/{rl['tn'] + rl['fp']} wrong answers rejected; "
        "the sample was drawn on strict labels, so the classes are no longer balanced")  # fmt: skip
    add("judge_tpr_lower_wilson_lenient_claude", round(rl["tpr_lo"], 4), "share", "judge-test.json", jl)
    add("judge_tnr_lower_wilson_lenient_claude", round(rl["tnr_lo"], 4), "share", "judge-test.json", jl)
    add("judge_can_gate_lenient", ok_l, "bool", "judge-test.json", jl,
        f"{nj}rule {rule_l}: Wilson lower bound of TNR {rl['tnr_lo']:.4f} against the floor {judge.TNR_FLOOR}")  # fmt: skip
    add("claude_cli_calls_used", _calls_used(root), "calls", "budget.jsonl", "real-claude-subscription",
        "ledger result lines; ceiling 900 for the module")  # fmt: skip
    add("bedrock_calls", 0, "calls", "docs/eval-gate.md", "real-laptop",
        "AWS credit $0.00 (Billing > Credits, 2026-11-29): no Bedrock call in this module")  # fmt: skip
    return {
        "schema": 1, "module": "eval-gate", "label": "real-claude-subscription",
        "ran_at": min(ran), "headline": "Accuracy with a 95% interval and run-to-run spread for three models on the SQL "
        "agent, a CI gate that rejects the table-names-only prompt (0.1667) but passes the prompt without descriptions "
        "(0.5669) and accepts the reference, and a judge calibrated on SQL truth.",
        "inputs": {"questions": "evals/questions.yml: 66 intents, every phrasing (first phrasing only for the degraded-2 candidate; claude: every third intent, first phrasing, 22 items per run)",
                   "scoring": "result sets by type against truth_sql, docs/eval-gate.md", "max_steps": runner.MAX_STEPS,
                   "bootstrap": {"resamples": stats.RESAMPLES, "seed": stats.SEED}, "margin_pp": gate.MARGIN_PP,
                   "judge_split": {"seed": judge.SEED, "dev_intents": judge.N_DEV_INTENTS},
                   "bedrock": "not run: AWS credit $0.00", "kept": "nothing: llama-server stopped with make model-stop"},
        "results": rows, "models": models,
        "replication": {"commands": ["make warehouse-data-build", "make eval-gate-model-start", "make eval-gate-run",
                                     "make model-stop", "make eval-gate-ci", "make eval-gate-card"], "seed": stats.SEED},
        "preview_features_used": [],
    }  # fmt: skip


def write(root=ROOT):
    return card.write(build_card(root), root=root)

