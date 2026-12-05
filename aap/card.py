"""Result cards: results/<module>/card.json (machine) and card.md (rendered from it, never edited by hand).

`write` masks, validates and renders; it refuses a card that would leak an identifier, whose label is not real-*,
that reports a Preview or Beta number, or that gives model accuracy to a `recorded` or `local` row.
`python -m aap.card check` checks every committed card and that each card.md is the rendering of its card.json.
"""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from aap import CARD_MODULES, ROOT
from aap.mask import Masker

SCHEMA_PATH = ROOT / "cards" / "schema.json"
WITHHELD_STATUS = ("Public Preview", "Private Preview", "Beta")
NOT_MEASURED = ("recorded", "local")
MODEL_LABELS = ("real-local-model", "real-bedrock", "real-claude-subscription")
ACCURACY_PREFIXES = ("accuracy", "judge_", "paired_accuracy", "recall", "noninferiority")


class CardError(ValueError):
    pass


def _schema():
    return json.loads(SCHEMA_PATH.read_text())


def problems(card, masker=None):
    """Every reason the card is not publishable; empty list = fine."""
    out = [
        f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
        for e in sorted(
            Draft202012Validator(_schema()).iter_errors(card),
            key=lambda e: list(e.absolute_path),
        )
    ]
    if out:
        return out
    if not card["label"].startswith("real-"):
        out.append(f"label: {card['label']!r} is not a real-* label")
    for r in card["results"]:
        if r["label"] in NOT_MEASURED and r["metric"].startswith(ACCURACY_PREFIXES):
            out.append(f"results.{r['metric']}: a {r['label']} row cannot carry model accuracy")
    non_ga = [r["metric"] for r in card["results"] if r["status"] in WITHHELD_STATUS]
    if non_ga and not card["preview_features_used"]:
        out.append(f"preview_features_used: empty, but results {non_ga} come from Preview or Beta features")
    if not card["models"] and any(r["label"] in MODEL_LABELS for r in card["results"]):
        out.append("models: empty, but a row is labelled as a model run")
    leaks = (masker or Masker()).leaks(json.dumps(card, sort_keys=True))
    if leaks:
        out.append(f"leak: {len(leaks)} identifier(s) left unmasked")
    return out


def validate(card, masker=None):
    found = problems(card, masker)
    if found:
        raise CardError("; ".join(found))


def _cell(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return "n/a"
    return str(value).replace("|", "\\|")


def render(card):
    lines = [
        f"# {card['module']}: result card",
        "",
        f"**{card['headline']}**",
        "",
        f"- Label: `{card['label']}`",
        f"- Ran at: {card['ran_at']}",
        "",
        "## Results",
        "",
        "| Metric | Value | Unit | Source | Status | Label |",
        "|---|---|---|---|---|---|",
    ]
    for r in card["results"]:
        lines.append(
            f"| {_cell(r['metric'])} | {_cell(r['value'])} | {_cell(r['unit'])} "
            f"| {_cell(r['source'])} | {r['status']} | `{r['label']}` |"
        )
    notes = [r for r in card["results"] if r.get("note")]
    if notes:
        lines += ["", "Notes:", ""] + [f"- `{r['metric']}`: {r['note']}" for r in notes]
    lines += ["", "## Models", ""]
    if card["models"]:
        lines += ["| Backend | Model | Version | Parameters |", "|---|---|---|---|"]
        for m in card["models"]:
            params = json.dumps(m["params"], sort_keys=True)
            lines.append(f"| {m['backend']} | {_cell(m['model'])} | {_cell(m['version'])} | {_cell(params)} |")
    else:
        lines.append("none (no model ran)")
    cost = card.get("cost")
    if cost:
        lines += ["", "## Cost", "", f"- Ceiling from the ledger: ${cost['ceiling_usd']:.2f}"]
        if "measured_usd" in cost:
            lines.append(
                f"- Measured: {_cell(cost['measured_usd'])}, from {cost.get('source', 'n/a')}, "
                f"read {cost.get('read_at', 'n/a')}"
            )
    rep = card["replication"]
    lines += [
        "",
        "## Inputs",
        "",
        "```json",
        json.dumps(card["inputs"], indent=2, sort_keys=True),
        "```",
        "",
        "## Replicate",
        "",
        f"Seed: {_cell(rep['seed'])}.",
        "",
        "```sh",
        *rep["commands"],
        "```",
        "",
        "## Preview or Beta features touched",
        "",
    ]
    if card["preview_features_used"]:
        lines += [f"- {f} (numbers withheld)" for f in card["preview_features_used"]]
    else:
        lines.append("none")
    return "\n".join(lines) + "\n"


def write(card, masker=None, root=ROOT):
    masker = masker or Masker()
    card = masker.mask_obj(card)
    validate(card, masker)
    out = Path(root) / "results" / card["module"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "card.json").write_text(json.dumps(card, indent=2, sort_keys=True) + "\n")
    (out / "card.md").write_text(render(card))
    return out


def committed_cards(root=ROOT):
    return sorted(Path(root).glob("results/*/card.json"))


def check(root=ROOT):
    found = []
    for path in committed_cards(root):
        rel = path.relative_to(root)
        try:
            card = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            found.append(f"{rel}: not JSON ({e})")
            continue
        own = problems(card) if isinstance(card, dict) else ["not a JSON object"]
        if isinstance(card, dict) and card.get("module") != path.parent.name:
            own.append(f"module {card.get('module')!r} does not match folder {path.parent.name!r}")
        if path.parent.name not in CARD_MODULES:
            own.append("folder is not one of the modules")
        md = path.with_name("card.md")
        if not own and (not md.is_file() or md.read_text() != render(card)):
            own.append("card.md missing or not rendered from card.json (use aap.card.write)")
        found += [f"{rel}: {p}" for p in own]
    return found


def main(argv):
    if argv[1:] != ["check"]:
        print("usage: python -m aap.card check", file=sys.stderr)
        return 2
    cards = committed_cards()
    found = check()
    for p in found:
        print(p)
    print(f"{len(cards)} card(s), {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
