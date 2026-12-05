"""docs/architecture.md: every path:line anchor and relative link exists, and the checker catches a bad one."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("render_architecture", ROOT / "scripts" / "render_architecture.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)


def test_page_anchors_exist(capsys):
    assert ra.check_paths(ROOT / "docs" / "architecture.md") == 0
    assert "PASS" in capsys.readouterr().out


def test_checker_flags_missing_file_and_line(tmp_path, capsys):
    page = tmp_path / "p.md"
    page.write_text("`aap/nope.py:1` and `aap/budget.py:99999`\n")
    assert ra.check_paths(page) == 1
    out = capsys.readouterr().out
    assert "missing: aap/nope.py" in out and "no line 99999 in aap/budget.py" in out


def test_every_diagram_label_is_in_the_page():
    labels = [t for t, _, _ in ra.FULL.values()]
    text = (ROOT / "docs" / "architecture.md").read_text().lower()
    assert [x for x in labels if x.lower().split(" (")[0] not in text and x != "Question"] == []
