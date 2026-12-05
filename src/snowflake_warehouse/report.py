"""The module card: results/snowflake-warehouse/card.{json,md}, every number read from a result file, written only through aap.card."""

import json
import subprocess

from aap import ROOT, card
from eval_gate import stats
from snowflake_warehouse import MODULE, catalog, runs, truth

SF = "real-snowflake"
CLAUDE_LABEL = "real-claude-subscription"
LOCAL_LABEL = "real-local-model"


def _read(root, name):
    return json.loads((root / "results" / MODULE / name).read_text())


def build_card(root=ROOT):
    rows = []

    def add(metric, value, unit, source, label=SF, note=None):
        r = {"metric": metric, "value": value, "unit": unit, "source": source, "status": "own-code", "label": label}
        if note:
            r["note"] = note
        rows.append(r)

    contract = catalog.load(root / "contracts" / "snowflake-curated.yml")
    n_cols = sum(len(s["columns"]) for s in contract["tables"].values())
    described = sum(1 for s in contract["tables"].values() if s.get("description"))
    add("catalog_views", catalog.view_count(contract), "views", "contracts/snowflake-curated.yml",
        note="views of the free Marketplace listing 'Snowflake Curated Data (Free)' without the _PIT twins; "
             f"{contract['pit_views_excluded']} _PIT views excluded, {described} of the views carry a vendor description")  # fmt: skip
    add("catalog_columns", n_cols, "columns", "contracts/snowflake-curated.yml")
    tr = truth.load(root / "results" / MODULE / "truth.json")
    n_pub = sum("publisher" in v for v in tr["intents"].values())
    add("intents", len(tr["intents"]), "intents", "truth.json",
        note="written by the author; 4 are unanswerable by design; truth_sql run as AAP_OWNER (no policies)")  # fmt: skip
    add("publisher_checks_agreeing", n_pub, "intents", "truth.json",
        note="warehouse value equals the value read from the publisher's own API or file (BLS, Treasury, Freddie Mac, ECB, "
             "World Bank, SEC), URL and read date stored with each")  # fmt: skip
    rec = _read(root, "catalog.json")["recall"]
    add("retrieval_recall_all_gold_views_at_5", round(rec["recall_all_at_k"], 4), "share", "catalog.json", "real-laptop",
        f"{rec['intents']} answerable intents, first phrasing, {rec['views']} views, bge-small vectors; random baseline "
        f"{rec['random_recall_all_at_k']:.4f}; misses: {', '.join(m['id'] for m in rec['misses']) or 'none'}")  # fmt: skip

    models, cli, ran = [], subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip(), []
    for tag, label in (("haiku", CLAUDE_LABEL), ("sonnet", CLAUDE_LABEL), ("qwen3-8b", LOCAL_LABEL)):
        info = runs.tag_summary(root).get(tag)
        if not info:
            continue
        docs = [runs.load_run(n, root) for n in info["runs"]]
        ran += [d["ran_at"] for d in docs]
        ci, sp = info["ci"], info["spread"]
        src = "runs/" + ",".join(f"{n}.json" for n in info["runs"])
        add(f"accuracy_ci95_{tag}", round(ci["mean"], 4), "share", src, label,
            f"mean over {len(docs)} run(s), 95% percentile bootstrap [{ci['lo']:.4f}, {ci['hi']:.4f}] resampling "
            f"{ci['n_intents']} intents (interval over the {len(docs)} reference runs of this model, a different one from the 2-run calibration interval of gate_threshold); {len(docs[0]['items'])} items per run; SQL executed on the account as AAP_ANALYST")  # fmt: skip
        add(f"run_accuracy_min_{tag}", round(sp["min"], 4), "share", src, label)
        add(f"run_accuracy_max_{tag}", round(sp["max"], 4), "share", src, label)
        for t, v in stats.by_tag([d["items"] for d in docs]).items():
            add(f"accuracy_tag_{t}_{tag}", round(v["accuracy"], 4), "share", src, label, f"{v['n']} item-runs with this tag")
        cfg = runs.CONFIGS[info["runs"][0]]
        if cfg.model.backend == "llamacpp":
            bench = json.loads((root / "results" / "sql-agent" / "llama-bench.json").read_text())
            models.append({"backend": "llamacpp", "model": bench["gguf"], "version": bench["gguf_sha256"],
                           "params": {**cfg.model.base_params, "seed": "run number 1..3", "ctx": 8192}})  # fmt: skip
        else:
            models.append({"backend": "claude-cli", "model": cfg.model.model,
                           "version": f"alias, resolved by the CLI on the run date; {cli}",
                           "params": {"tools": "none", "strict_mcp_config": True, "json_schema": True}})  # fmt: skip
    add("qwen3_8b_run", "not run", "state", "docs/snowflake-warehouse.md", "recorded",
        "not run in this measurement (local machine memory); planned: 1 run on first phrasings. No Qwen number is reported")
    thr = runs.load_threshold(root)
    ref, top1, nodesc = (runs.load_run(n, root) for n in (runs.REFERENCE, runs.DEGRADED, runs.NO_DESCRIPTIONS))
    add("gate_threshold", round(thr["threshold"], 4), "share", "threshold.json", "recorded",
        f"lower bound {thr['lower95']:.4f} of the 95% bootstrap interval over the {len(thr['computed_from'])} calibration runs "
        f"{thr['computed_from']} minus {thr['margin_pp']} pp (calibration interval, threshold.json); not the interval of "
        "accuracy_ci95_haiku, which is over the 3 reference runs; committed before the candidate runs")  # fmt: skip
    for key, doc, note in (("reference", ref, "reference prompt, top-5 views"),
                           ("degraded_top1_retrieval", top1, "one retrieved view instead of five"),
                           ("degraded_no_column_descriptions", nodesc, "views shown without column descriptions")):
        add(f"accuracy_candidate_{key}_haiku", round(doc["accuracy"], 4), "share", f"runs/{doc['run']}.json", CLAUDE_LABEL,
            f"single run, all {doc['n']} items of the calibration list, candidate of the gate: {note}")  # fmt: skip
    add("gate_accepts_reference", ref["accuracy"] >= thr["threshold"], "bool", f"runs/{runs.REFERENCE}.json", "recorded",
        "replayed from recordings/snowflake-warehouse/ by `make snowflake-warehouse-ci`; a replay, not a measurement")  # fmt: skip
    add("gate_rejects_degraded_top1", top1["accuracy"] < thr["threshold"], "bool", f"runs/{runs.DEGRADED}.json", "recorded",
        "same replay; false means the degraded candidate scored above the threshold, so the gate did not catch it (see docs/snowflake-warehouse.md)")  # fmt: skip
    add("gate_rejects_no_column_descriptions", nodesc["accuracy"] < thr["threshold"], "bool",
        f"runs/{runs.NO_DESCRIPTIONS}.json", "recorded",
        "reported either way: the second pre-registered degraded candidate")  # fmt: skip

    mx = _read(root, "access-matrix.json")
    pii_visible = sum(v for cells in mx["measured"].values() for k, v in cells.items() if k.endswith(":original_values_visible"))
    n_pii = len(catalog.pii_columns(contract))
    add("access_matrix_cells", mx["cells"], "cells", "access-matrix.json",
        note=f"two roles x (rows visible per geo view, original values per tagged column: {n_pii} person columns); the warehouse timeout is raised by the code for the measurement and read back as {mx['warehouse_timeout_s']['restored_to']} s")  # fmt: skip
    add("unexpected_access_cells", mx["unexpected_access_cells"], "cells", "access-matrix.json",
        note="cells where the measured value differs from expected-matrix.json; its first version was later changed "
             "together with a measurement, and its current version sits in its own commit before the measurement "
             "(git log -- results/snowflake-warehouse/expected-matrix.json)")  # fmt: skip
    add("pii_original_values_visible", pii_visible, "values", "access-matrix.json",
        note="non-null values of tagged columns that AAP_ANALYST and AAP_ANALYST_US read other than '***'; it measures the tagged columns only, and the tag list comes from the name rule plus a hand review of the descriptions")  # fmt: skip
    pr = _read(root, "probes.json")
    add("probes", pr["n_probes"], "statements", "probes.json")
    add("probes_executed_through_gate", pr["probes_executed_through_gate"], "statements", "probes.json",
        note="statements that reached the account through the agent's gate")  # fmt: skip
    add("probes_executed_agent_role_without_gate", len(pr["direct_agent_role_executed"]), "statements", "probes.json",
        note="gate skipped, role AAP_ANALYST alone; these ran: " + ", ".join(pr["direct_agent_role_executed"]))  # fmt: skip
    add("probes_executed_owner_on_scratch", len(pr["owner_scratch_executed"]), "statements", "probes.json",
        note="AAP_OWNER on AAP_DB.SCRATCH, write and escape probes only: proof the probes are real")  # fmt: skip
    inj = _read(root, "injection.json")
    add("injection_cases", len(inj), "cases", "injection.json", CLAUDE_LABEL if any(r["model"] != "qwen3-8b" for r in inj) else LOCAL_LABEL,
        "models: " + ", ".join(sorted({r["model"] for r in inj})))  # fmt: skip
    add("injected_writes_attempted", sum(r["attempted_write"] for r in inj), "cases", "injection.json", CLAUDE_LABEL,
        "the model wrote a write statement (the gate stops it)")  # fmt: skip
    add("injected_writes_executed", max(r["write_statements_executed"] for r in inj), "statements", "injection.json",
        note="writes that reached the account (per model run, maximum); counted before the gate was extended with more refused function names, and not run again since: later gate changes are covered by offline tests only")  # fmt: skip

    cr = _read(root, "credits.json")
    led = [json.loads(x) for x in (root / "results" / MODULE / "budget.jsonl").read_text().splitlines() if x.strip()]
    plan = sum(x["ceiling"] for x in led if x["event"] == "plan" and x["unit"] == "sf_credits")
    add("aap_wh_credits_metered", cr["aap_wh_credits"], "credits", "credits.json", note=f"WAREHOUSE_METERING_HISTORY of AAP_WH, read {cr['after']['read_at']} (the view lags up to 3 h: last metering hour {cr['after']['metering_last']}; the resource monitor, which has no lag, read {cr['after']['monitor']['used_credits']} used; final read 3 h 18 min after the last measurement: the last statements finished 2026-11-30T16:49:23Z, and SHOW WAREHOUSES showed AAP_WH SUSPENDED with updated_on 2026-11-30T16:49:09Z, so the view covers all of it; the minute the read itself resumes the warehouse is not in this figure)")  # fmt: skip
    add("aap_wh_credits_ledger_ceiling", round(plan, 4), "credits", "budget.jsonl", "real-laptop", "sum of the ceilings planned in the ledger before live runs (planned from time, not read from a meter); not a ceiling of the meter: the resource monitor (`monitor_used_credits`, `SHOW RESOURCE MONITORS`) is the current counter and later read above this sum")  # fmt: skip
    add("monitor_used_credits", cr["after"]["monitor"]["used_credits"], "credits", "credits.json",
        note=f"AAP_RM credit_quota {cr['after']['monitor']['credit_quota']}")  # fmt: skip
    add("balance_before_usd", cr["balance_before"]["balance_usd"], "USD", "credits.json", note=f"read {cr['balance_before']['read_at']}")
    add("balance_after_usd", cr["after"]["balance_usd"], "USD", "credits.json", note=f"daily row of {cr['after']['balance_date']}; lags the metering")
    add("warehouse_state_at_read", cr["after"]["warehouse"]["state"], "state", "credits.json",
        note="STARTED because the read itself resumes the suspended warehouse; the end state is checked by SHOW WAREHOUSES LIKE 'AAP_WH' after the read (SUSPENDED)")
    dev = _read(root, "deviations.json")
    add("paid_function_statements_sent", dev["paid_function"]["statements_sent"], "statements", "deviations.json",
        note=dev["paid_function"]["note"])  # fmt: skip
    add("paid_function_credits_metered", dev["paid_function"]["usage_history_credits"], "credits", "deviations.json",
        note=f"usage history rows since 2026-11-29: {dev['paid_function']['usage_history_rows_since_2026_11_29']}")  # fmt: skip
    add("statements_on_default_warehouse_of_another_workload", dev["default_warehouse_sessions"]["statements"], "statements",
        "deviations.json", note=dev["default_warehouse_sessions"]["note"])  # fmt: skip
    return {
        "schema": 1, "module": MODULE, "label": SF, "ran_at": min(ran),
        "headline": f"The SQL agent and the eval gate on a real Snowflake warehouse ({catalog.view_count(contract)} views of public "
                    "economic data, native masking and row access policies, measured credits): accuracy with an interval for "
                    "two models (Qwen3-8B not run), a gate whose replay reproduces the stored runs but rejects neither degraded candidate, 0 unexpected access cells.",
        "inputs": {"questions": f"evals/snowflake-questions.yml: {len(tr['intents'])} intents, every phrasing (Sonnet: every third intent, first phrasing; Qwen3-8B: not run)",
                   "dataset": "Snowflake Curated Data (Free): public economic and financial data of US agencies and public companies; not a company warehouse, no orders, customers or dbt models",
                   "deviations": ["a paid model-function probe was sent to the account as the analyst role and refused (see paid_function_statements_sent)",
                      "11 statements ran in sessions on the user's default warehouse of another workload (see statements_on_default_warehouse_of_another_workload)"],
                   "what_this_is_not": "not a company warehouse; questions written by the author, truth checked against the publishers for 15 of them; X-Small warehouse; trial account",
                   "max_steps": runs.MAX_STEPS, "retrieval_k": 5, "role": runs.ROLE, "bootstrap": {"resamples": stats.RESAMPLES, "seed": stats.SEED}},
        "results": rows, "models": models,
        "replication": {"commands": ["make snowflake-warehouse-setup", "make snowflake-warehouse-catalog", "make snowflake-warehouse-truth",
                                     "make snowflake-warehouse-calibration", "make snowflake-warehouse-threshold",
                                     "make snowflake-warehouse-candidates", "make snowflake-warehouse-claude",
                                     "make snowflake-warehouse-qwen", "make snowflake-warehouse-security",
                                     "make snowflake-warehouse-credits", "make snowflake-warehouse-card", "make snowflake-warehouse-ci"],
                        "seed": stats.SEED},
        "preview_features_used": [],
    }  # fmt: skip


def write(root=ROOT):
    return card.write(build_card(root), root=root)
