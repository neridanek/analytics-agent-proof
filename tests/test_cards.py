import copy
import json

import pytest

from aap import card
from aap.mask import Masker


def good():
    return {
        "schema": 1,
        "module": "sql-agent",
        "label": "real-claude-subscription",
        "headline": "Every answer carried the SQL that produced it; no write statement was executed.",
        "ran_at": "2026-12-01T10:00:00Z",
        "inputs": {"items": 20, "seed": 7},
        "results": [
            {"metric": "sql_shown_share", "value": 1, "unit": "ratio", "source": "results/sql-agent/run.jsonl",
             "status": "own-code", "label": "real-claude-subscription"},
            {"metric": "accuracy_recorded_replay", "value": None, "unit": "ratio", "source": "recordings",
             "status": "own-code", "label": "real-claude-subscription", "note": "n/a"},
            {"metric": "feature_x_latency", "value": "withheld", "unit": "ms", "source": "docs page",
             "status": "Public Preview", "label": "real-aws", "note": "Preview on the run date"},
        ],
        "models": [{"backend": "claude-cli", "model": "claude-sonnet-5-5", "version": "2.1.332", "params": {}}],
        "replication": {"commands": ["make sql-agent-smoke"], "seed": 7},
        "preview_features_used": ["feature x"],
    }


def test_good_card_has_no_problems():
    assert card.problems(good()) == []


def test_non_real_card_label_refused():
    c = good()
    c["label"] = "recorded"
    assert card.problems(c)  # schema enum
    c["label"] = "real-laptop"
    c["models"] = []
    assert any("labelled as a model run" in p for p in card.problems(c))


def test_preview_number_must_be_withheld():
    c = good()
    c["results"][2]["value"] = 12
    assert card.problems(c)


def test_preview_needs_feature_list():
    c = good()
    c["preview_features_used"] = []
    assert any("preview_features_used" in p for p in card.problems(c))


def test_recorded_row_cannot_carry_accuracy():
    c = good()
    c["results"][1]["label"] = "recorded"
    c["results"][1]["value"] = 0.9
    assert any("cannot carry model accuracy" in p for p in card.problems(c))


def test_missing_label_on_row_refused():
    c = good()
    del c["results"][0]["label"]
    assert card.problems(c)


def test_write_masks_and_check_passes(tmp_path):
    c = good()
    c["inputs"]["owner"] = "/Users/someone/work"
    out = card.write(c, root=tmp_path)
    written = json.loads((out / "card.json").read_text())
    assert written["inputs"]["owner"] == "/Users/<user>/work"
    assert card.check(tmp_path) == []


def test_write_refuses_registered_secret(tmp_path):
    c = good()
    c["headline"] = "Run finished; project abcd1234efgh5678 shows every trace in Langfuse."
    m = Masker()
    m.add("abcd1234efgh5678", "<project>")
    out = card.write(c, masker=m, root=tmp_path)  # masked, so it is written without the id
    assert "abcd1234efgh5678" not in (out / "card.json").read_text()
    raw = copy.deepcopy(c)
    assert card.problems(raw, masker=m)  # the unmasked card is refused


def test_check_detects_hand_edited_markdown(tmp_path):
    out = card.write(good(), root=tmp_path)
    (out / "card.md").write_text("edited by hand\n")
    assert any("not rendered from card.json" in p for p in card.check(tmp_path))


def test_check_detects_wrong_folder(tmp_path):
    out = card.write(good(), root=tmp_path)
    (tmp_path / "results" / "other").mkdir()
    (out / "card.json").rename(tmp_path / "results" / "other" / "card.json")
    assert any("does not match folder" in p for p in card.check(tmp_path))


def test_committed_cards_pass():
    assert card.check() == []


def test_schema_is_valid_draft_2020():
    pytest.importorskip("jsonschema")
    from jsonschema import Draft202012Validator

    Draft202012Validator.check_schema(json.loads(card.SCHEMA_PATH.read_text()))
