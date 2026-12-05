"""The module card: results/multi-agent-routing/card.{json,md}, written only through aap.card.write."""

import json
import tomllib

import yaml

from aap import ROOT, card
from eval_gate import stats as egs
from multi_agent_routing import graph as G
from multi_agent_routing import runner, stats

LABEL = runner.LABEL
LK = "match_posthoc_lenient"  # post-hoc lenient score field, see docs/multi-agent-routing.md Addendum B


def complete_pairs(root):
    out = []
    for n in runner.RUNS:
        s, g = runner.runs_dir(root) / f"single-{n}.json", runner.runs_dir(root) / f"graph-{n}.json"
        if s.is_file() and g.is_file():
            out.append((runner.load_run(f"single-{n}", root), runner.load_run(f"graph-{n}", root)))
    return out


def calls_used(root):
    p = root / "results" / G.MODULE / "budget.jsonl"
    lines = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    return sum(1 for x in lines if x["event"] == "result" and x.get("calls") == 1)


def sum_tokens(docs):
    t = {}
    for d in docs:
        for i in d["items"]:
            for tag, v in i["tokens"].items():
                a = t.setdefault(tag, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
                for k in a:
                    a[k] += v[k]
    return t


def per_question(docs):
    n = sum(d["n"] for d in docs)
    t = sum_tokens(docs)
    return {"usd": stats.usd(t) / n, "tokens": sum(v["input_tokens"] + v["output_tokens"] for v in t.values()) / n,
            "calls": sum(v["calls"] for v in t.values()) / n, "by_tag": t, "n": n}  # fmt: skip


def build_card(root=ROOT):
    pairs = complete_pairs(root)
    singles, graphs = [p[0] for p in pairs], [p[1] for p in pairs]
    si, gi = [d["items"] for d in singles], [d["items"] for d in graphs]
    ci = stats.paired_ci(si, gi)
    ver = stats.verdict(ci)
    counts = stats.pair_counts(si, gi)
    acc_s, acc_g = egs.bootstrap(si), egs.bootstrap(gi)
    qs, qg = per_question(singles), per_question(graphs)
    n_items = len(si[0])
    share = sum(i["route"] == "cheap" for d in graphs for i in d["items"]) / sum(d["n"] for d in graphs)
    pays = ver == "PASS" and qg["usd"] < qs["usd"]
    cheap_g = [i for d in graphs for i in d["items"] if i["route"] == "cheap"]
    strong_g = [i for d in graphs for i in d["items"] if i["route"] == "strong"]
    cheap_ids = [{i["id"] for i in d["items"] if i["route"] == "cheap"} for d in graphs]
    cheap_s = [i for d, ids in zip(singles, cheap_ids, strict=True) for i in d["items"] if i["id"] in ids]
    strong_s = [i for d, ids in zip(singles, cheap_ids, strict=True) for i in d["items"] if i["id"] not in ids]
    simple_ids = {i["id"] for i in yaml.safe_load((root / "evals" / "questions.yml").read_text()) if "simple" in i["tags"]}

    def acc(xs):
        return sum(bool(x["match"]) for x in xs) / len(xs) if xs else None

    rows = []

    def add(metric, value, unit, source, note=None):
        r = {"metric": metric, "value": value, "unit": unit, "source": source, "status": "own-code", "label": LABEL}
        if note:
            r["note"] = note
        rows.append(r)

    src = "runs/*.json"
    runs = len(pairs)
    add("paired_accuracy_diff_ci95", round(ci["mean"], 4), "share points", src,
        f"graph minus single (Sonnet), mean over {runs} paired run(s) and {n_items} intents; 95% percentile bootstrap "
        f"[{ci['lo']:.4f}, {ci['hi']:.4f}] resampling intents ({ci['resamples']} resamples, seed {ci['seed']}); item pairs "
        f"{counts}")  # fmt: skip
    add("paired_diff_ci95_low", round(ci["lo"], 4), "share points", src)
    add("paired_diff_ci95_high", round(ci["hi"], 4), "share points", src)
    add("noninferiority_verdict", ver, "PASS/FAIL", src,
        f"PASS when the lower bound {ci['lo']:.4f} is above -{stats.MARGIN}; margin pre-registered in docs/multi-agent-routing.md "
        "before the first run")  # fmt: skip
    add("noninferiority_margin_pp", stats.MARGIN * 100, "pp", "docs/multi-agent-routing.md")
    for tag, b, ru in (("single", acc_s, si), ("graph", acc_g, gi)):
        add(f"accuracy_ci95_{tag}", round(b["mean"], 4), "share", src,
            f"mean accuracy over {len(ru)} run(s), 95% percentile bootstrap [{b['lo']:.4f}, {b['hi']:.4f}] resampling "
            f"{b['n_intents']} intents; {n_items} items per run (first phrasing of each intent)")  # fmt: skip
        add(f"runs_{tag}", len(ru), "runs", src)
        add(f"run_accuracy_min_{tag}", round(min(egs.run_accuracy(x) for x in ru), 4), "share", src)
        add(f"run_accuracy_max_{tag}", round(max(egs.run_accuracy(x) for x in ru), 4), "share", src)
    cil, countsl = stats.paired_ci(si, gi, key=LK), stats.pair_counts(si, gi, key=LK)
    verl = stats.verdict(cil)
    nl = "POST-HOC lenient scorer (docs/multi-agent-routing.md Addendum B), not the registered rule: "
    add("paired_accuracy_diff_lenient_ci95", round(cil["mean"], 4), "share points", src,
        f"{nl}graph minus single, mean over {runs} paired run(s) and {n_items} intents; 95% percentile bootstrap "
        f"[{cil['lo']:.4f}, {cil['hi']:.4f}] ({cil['resamples']} resamples, seed {cil['seed']}); item pairs {countsl}")  # fmt: skip
    add("paired_diff_lenient_ci95_low", round(cil["lo"], 4), "share points", src)
    add("paired_diff_lenient_ci95_high", round(cil["hi"], 4), "share points", src)
    add("noninferiority_verdict_lenient", verl, "PASS/FAIL", src,
        f"{nl}PASS when the lower bound {cil['lo']:.4f} is above -{stats.MARGIN}; the registered verdict above is the strict one")  # fmt: skip
    for tag, ru in (("single", si), ("graph", gi)):
        bl = egs.bootstrap(ru, key=LK)
        add(f"accuracy_lenient_ci95_{tag}", round(bl["mean"], 4), "share", src,
            f"{nl}mean accuracy over {len(ru)} run(s), 95% percentile bootstrap [{bl['lo']:.4f}, {bl['hi']:.4f}] resampling "
            f"{bl['n_intents']} intents")  # fmt: skip
    add("routed_to_cheap_share", round(share, 4), "share", src,
        f"share of questions the planner routed to Haiku, mean over {runs} graph run(s)")  # fmt: skip
    add("accuracy_graph_cheap_routed", round(acc(cheap_g), 4) if cheap_g else None, "share", src,
        f"graph arm, questions routed to Haiku (n={len(cheap_g)} item-runs)")  # fmt: skip
    add("accuracy_single_on_cheap_routed", round(acc(cheap_s), 4) if cheap_s else None, "share", src,
        "single arm (Sonnet) on the same items the graph routed to Haiku, same run number")  # fmt: skip
    add("accuracy_graph_strong_routed", round(acc(strong_g), 4) if strong_g else None, "share", src,
        f"graph arm, questions routed to Sonnet (n={len(strong_g)} item-runs)")  # fmt: skip
    add("accuracy_single_on_strong_routed", round(acc(strong_s), 4) if strong_s else None, "share", src,
        "single arm on the items the graph routed to Sonnet")  # fmt: skip
    tg = [i for d in graphs for i in d["items"]]
    for name, pick in (("tag_simple", lambda i: i["id"] in simple_ids), ("tag_other", lambda i: i["id"] not in simple_ids)):
        sel = [i for i in tg if pick(i)]
        add(f"routed_to_cheap_share_{name}", round(sum(i["route"] == "cheap" for i in sel) / len(sel), 4), "share", src,
            f"planner labels against the question set's own tags (descriptive, never used for routing); n={len(sel)}")  # fmt: skip
    add("sendback_share", round(sum(bool(i["sendbacks"]) for i in tg) / len(tg), 4), "share", src,
        "share of graph questions the checker sent back to Sonnet")  # fmt: skip
    pl = tomllib.loads(stats.PRICES.read_text())
    note_usd = (f"label price-list: list-price equivalent of measured tokens, NOT billed (subscription); Anthropic price page "
                f"{pl['meta']['source']} read {pl['meta']['read_at']}: Haiku 5.5 ${pl['models']['haiku']['input_usd_per_mtok']}/"
                f"${pl['models']['haiku']['output_usd_per_mtok']}, Sonnet 5.5 ${pl['models']['sonnet']['input_usd_per_mtok']}/"
                f"${pl['models']['sonnet']['output_usd_per_mtok']} per MTok in/out; all input tokens at the base rate (upper bound)")  # fmt: skip
    add("usd_per_question_routed", round(qg["usd"], 6), "usd (price-list)", "runs/graph-*.json, prices.toml", note_usd)
    add("usd_per_question_single", round(qs["usd"], 6), "usd (price-list)", "runs/single-*.json, prices.toml", note_usd)
    add("usd_cost_ratio_routed_to_single", round(qg["usd"] / qs["usd"], 4), "ratio", "runs/*.json, prices.toml",
        "price-list equivalent of the graph divided by that of the single agent")  # fmt: skip
    add("tokens_per_question_routed", round(qg["tokens"], 1), "tokens", "runs/graph-*.json",
        "input plus output tokens of every model call of the graph (planner, SQL, send-back) per question")  # fmt: skip
    add("tokens_per_question_single", round(qs["tokens"], 1), "tokens", "runs/single-*.json")
    add("model_calls_per_question_routed", round(qg["calls"], 3), "calls", "runs/graph-*.json")
    add("model_calls_per_question_single", round(qs["calls"], 3), "calls", "runs/single-*.json")
    add("graph_pays_off", pays, "bool", "runs/*.json",
        "true only when the verdict is PASS and the price-list cost per question is below the single agent's; "
        f"verdict {ver}, cost ratio {qg['usd'] / qs['usd']:.3f}")  # fmt: skip
    add("claude_cli_calls_used", calls_used(root), "calls", "budget.jsonl", "ledger result lines; ceiling 900 for the module")
    add("bedrock_calls", 0, "calls", "docs/multi-agent-routing.md", "AWS credit $0.00 (2026-11-29): no Bedrock call in this module")
    mdoc = json.loads((root / "results" / G.MODULE / "models.json").read_text())
    models = [{"backend": "claude-cli", "model": m.model,
               "version": f"alias resolved to {','.join(mdoc['aliases'][m.model])} on {mdoc['ran_at']}; {mdoc['cli_version']}",
               "params": {"tools": "none", "strict_mcp_config": True, "json_schema": True}} for m in G.MODELS.values()]  # fmt: skip
    ran = min(d["ran_at"] for d in singles + graphs)
    headline = (f"Planner/SQL/checker graph against the single Sonnet agent on {n_items} intents: paired accuracy difference "
                f"{ci['mean']:+.3f} (95% CI [{ci['lo']:+.3f}, {ci['hi']:+.3f}]), non-inferiority {ver} at 10 pp, "
                f"{share:.0%} of questions on Haiku, price-list cost {qg['usd'] / qs['usd']:.0%} of the single agent.")  # fmt: skip
    return {
        "schema": 1, "module": "multi-agent-routing", "label": LABEL, "ran_at": ran, "headline": headline,
        "inputs": {"questions": f"evals/questions.yml: {n_items} intents, first phrasing of each, same items in both arms",
                   "arms": "single: sql-agent graph on Sonnet, full schema; graph: planner (Haiku) / sql (Haiku or Sonnet) / "
                           "checker (deterministic)",
                   "routing_rule": "planner difficulty simple -> Haiku, anything else -> Sonnet; checker send-back once, on Sonnet",
                   "retrieval": "catalog-retrieval, committed vectors, K_TABLES 5, K_METRICS 2", "max_steps": G.MAX_STEPS,
                   "runs": f"{runs} paired runs (single-N and graph-N)", "margin_pp": stats.MARGIN * 100,
                   "bootstrap": {"resamples": stats.RESAMPLES, "seed": stats.SEED},
                   "bedrock": "not run: AWS credit $0.00", "kept": "nothing: no local model, no container"},
        "results": rows, "models": models,
        "replication": {"commands": ["make warehouse-data-build", "make multi-agent-routing-resolve",
                                     "make multi-agent-routing-run", "make multi-agent-routing-card"], "seed": stats.SEED},
        "preview_features_used": [],
    }  # fmt: skip


def write(root=ROOT):
    return card.write(build_card(root), root=root)
