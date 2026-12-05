#!/usr/bin/env python3
"""Render the architecture diagrams in docs/img/ (Graphviz `dot` binary, stdlib Python).

    python3 scripts/render_architecture.py                     # write the .dot sources, then PNG + SVG
    python3 scripts/render_architecture.py --check-paths docs/architecture.md

Fixed-size renders (social posts) are scaled to fit the canvas and centred with Graphviz `viewport`, so the
PNG is exactly W x H pixels. `--check-paths` checks that every `path:line` anchor and every relative link
in a Markdown page points at an existing file (and line).
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"

HEAD = """digraph aap {{
  graph [rankdir={rankdir}, bgcolor="#FFFFFF", fontname="Helvetica", fontcolor="#1E2B37", nodesep=0.3, ranksep=0.45,
         pad=0.2, newrank=true, labelloc=t, labeljust=c, fontsize={tsize},
         label=<<B>analytics-agent-proof</B><BR/><FONT POINT-SIZE="{dsize}">an agent over a data warehouse, and the harness around it</FONT><BR/><FONT POINT-SIZE="{ssize}" COLOR="#4A5C6B">{legend}</FONT><BR/><FONT POINT-SIZE="6"> </FONT>>];
  node  [shape=box, style="rounded,filled", fontname="Helvetica", fontsize={fsize}, fontcolor="#1E2B37", color="#5B7083",
         penwidth=2, fillcolor="#E4EBF2", margin="0.14,0.08"];
  edge  [color="#2E4A62", penwidth=2.5, arrowsize=1.0, fontname="Helvetica", fontsize={esize}, fontcolor="#4A5C6B"];
"""

# (id, title, subtitle, attrs). Every label is a word of the repo (docs/architecture.md, "Components").
FULL = {
    "q": ("Question", "evals/questions.yml", ', fillcolor="#FFFFFF"'),
    "plan": ("Planner", "Haiku: difficulty + plan", ""),
    "cat": ("Catalog retrieval", "tables and metrics", ""),
    "route": ("Routing", "simple: Haiku, hard: Sonnet", ""),
    "sqla": ("SQL agent", "write SQL, retry on error", ""),
    "gate": ("SQL gate", "one copy, agent and MCP", ', fillcolor="#D3DEE9", penwidth=3'),
    "wh": ("DuckDB warehouse", "READ_ONLY, nine tables", ', fillcolor="#D3DEE9", penwidth=3'),
    "chk": ("Checker", "no model, one send-back", ""),
    "ident": ("Identities", "masks + row filters", ""),
    "mcp": ("MCP server", "AWS Lambda, Function URL", ""),
    "tf": ("Terraform", "apply, destroy", ""),
    "llm": ("Claude subscription", "claude -p", ', fillcolor="#FFFFFF"'),
    "egate": ("eval-gate", "95% intervals", ""),
    "ci": ("CI gate", "replays recordings", ""),
    "trace": ("Tracer", "JSONL spans", ""),
    "lf": ("Langfuse Cloud", "traces", ', fillcolor="#FFFFFF"'),
    "led": ("Budget ledger", "append-only", ""),
    "card": ("Result cards", "results/*/card.md", ', fillcolor="#FFFFFF"'),
    "sf": ("Snowflake warehouse", "229 views, native policies", ', fillcolor="#D3DEE9", penwidth=3'),
    "bed": ("Bedrock", "0 calls", ', style="rounded,filled,dashed", color="#8A9BAD", fontcolor="#6B7B8A", fillcolor="#F1F3F5"'),
    "dbx": ("Databricks", "not run", ', style="rounded,filled,dashed", color="#8A9BAD", fontcolor="#6B7B8A", fillcolor="#F1F3F5"'),
}
SHORT = ["q", "plan", "route", "sqla", "gate", "wh", "sf", "mcp", "egate", "trace", "led", "card", "bed"]

EDGES = [  # (a, b, dashed, label)
    ("q", "plan", 0, ""), ("cat", "plan", 0, ""), ("plan", "route", 0, ""), ("route", "sqla", 0, ""),
    ("sqla", "gate", 0, ""), ("gate", "wh", 0, ""), ("gate", "sf", 0, ""), ("wh", "chk", 0, ""), ("chk", "sqla", 0, "send back"),
    ("ident", "wh", 0, ""), ("sqla", "llm", 0, ""), ("tf", "mcp", 0, ""), ("mcp", "gate", 0, ""),
    ("q", "egate", 1, ""), ("egate", "ci", 1, ""), ("sqla", "trace", 1, ""), ("trace", "lf", 1, ""),
    ("sqla", "led", 1, ""), ("egate", "card", 1, ""), ("led", "card", 1, ""), ("trace", "card", 1, ""),
    ("sqla", "bed", 1, "not used"),
]

CLUSTERS = [  # (name, label, members)
    ("laptop", "Laptop", ["q", "plan", "cat", "route", "sqla", "gate", "wh", "chk", "ident", "egate", "trace", "led", "card"]),
    ("aws", "AWS", ["mcp", "tf"]),
    ("ext", "Outside the laptop", ["llm", "lf", "ci", "sf", "bed", "dbx"]),
]


def build(short, rankdir, sizes):
    ids = SHORT if short else list(FULL)
    fs, ss, ts, es = sizes
    legend = "solid: question path    dashed: measurement<BR/>grey dashed: in the code, did not run" if short else "solid arrow: question path    dashed arrow: measurement    grey dashed: in the code, did not run"
    out = HEAD.format(rankdir=rankdir, tsize=ts, ssize=ss, fsize=fs, esize=es, dsize=ss + 4, legend=legend)
    for name, label, members in CLUSTERS:
        members = [m for m in members if m in ids]
        if not members:
            continue
        out += f'  subgraph cluster_{name} {{\n    label=<<B>{label}</B>>; fontsize={ss}; labeljust=r; style="rounded,dashed"; color="#8A9BAD"; penwidth=2; bgcolor="#FAFBFC";\n'
        for m in members:
            title, sub, extra = FULL[m]
            out += f'    {m} [label=<<B>{title}</B><BR/><FONT POINT-SIZE="{fs - 4}">{sub}</FONT>>{extra}];\n'
        out += "  }\n"
    for a, b, dashed, label in EDGES:
        if a in ids and b in ids:
            attrs = ['style=dashed'] if dashed else []
            if label:
                attrs.append(f'xlabel="{label}"')
            if (a, b) == ("chk", "sqla"):
                attrs.append("constraint=false")
            out += f'  {a} -> {b}' + (f' [{", ".join(attrs)}]' if attrs else "") + ";\n"
    if short and rankdir == "TB":  # tall canvas: stack AWS and the grey box under the warehouse
        out = out.replace("  mcp -> gate;", "  gate -> mcp [dir=back];")
        out += "  wh -> bed [style=invis];\n"
    return out + "}\n"


MARGIN = 20
# source, stem, canvas or None, margin, builder args, font sizes (node, sub, title, edge)
TARGETS = [
    ("architecture.dot", "architecture", None, MARGIN, (False, "TB", (20, 15, 28, 15))),
    ("architecture-1200x627.dot", "architecture-1200x627", (1200, 627), MARGIN, (True, "LR", (28, 18, 34, 20))),
    ("architecture-1080x1350.dot", "architecture-1080x1350", (1080, 1350), 34, (True, "TB", (26, 18, 32, 20))),
]


def dot(args, src):
    return subprocess.run(["dot", *args, str(src)], check=True, capture_output=True).stdout


def bounding_box(src):
    out = dot(["-Gdpi=72", "-Tdot"], src).decode()
    x0, y0, x1, y1 = (float(v) for v in re.search(r'bb="([^"]+)"', out).group(1).split(","))
    return x1 - x0, y1 - y0


def finish_svg(path, size, bg):
    """Give the SVG a full-canvas background and pixel units (Graphviz paints only the drawing)."""
    text = path.read_text()
    if size:
        w, h = size
        text = re.sub(r'<svg width="[^"]+" height="[^"]+"', f'<svg width="{w}px" height="{h}px"', text, count=1)
        text = re.sub(r"(<svg[^>]*>)", rf'\1\n<rect width="100%" height="100%" fill="{bg}"/>', text, count=1)
    path.write_text(text)


def render(src_name, stem, size, margin, spec):
    src = IMG / src_name
    src.write_text(build(*spec))
    bg = re.search(r'bgcolor="([^"]+)"', src.read_text()).group(1)
    png, svg = IMG / f"{stem}.png", IMG / f"{stem}.svg"
    if size:
        w, h = size
        bw, bh = bounding_box(src)
        zoom = min((w - 2 * margin) / bw, (h - 2 * margin) / bh)
        common = ["-Gdpi=72", f"-Gviewport={w},{h},{zoom:.4f}"]
    else:
        zoom = 1.0
        common = []
    png.write_bytes(dot([*common, *([] if size else ["-Gdpi=144"]), "-Tpng"], src))
    svg.write_bytes(dot([*common, "-Tsvg"], src))
    finish_svg(svg, size, bg)
    print(f"{png.relative_to(ROOT)}  {svg.relative_to(ROOT)}  zoom {zoom:.2f}")


def heading_anchors(text):
    out = set()
    for line in text.splitlines():
        m = re.match(r"#{1,6}\s+(.*)", line)
        if m:
            slug = re.sub(r"[^\w\- ]", "", m.group(1).strip().lower()).replace(" ", "-")
            out.add(slug)
    return out


def check_paths(md):
    """Every `path:line` (or `path`) in backticks and every relative link must exist."""
    md = Path(md)
    text = md.read_text()
    bad, n = [], 0
    for m in re.finditer(r"`([A-Za-z0-9_./-]+/[A-Za-z0-9_.-]+)(?::(\d+)(?:-(\d+))?)?`", text):
        path, first, last = m.group(1), m.group(2), m.group(3) or m.group(2)
        if path.startswith("results/") and "*" in path or "<" in path or "*" in path:
            continue
        n += 1
        p = ROOT / path
        if not p.exists():
            bad.append(f"missing: {path}")
        elif first and (not p.is_file() or int(last) > len(p.read_text().splitlines())):
            bad.append(f"no line {last} in {path}")
    for m in re.finditer(r"\]\(([^)#:]+\.(?:md|png|svg|dot))(?:#([^)]*))?\)", text):
        target = md.parent / m.group(1)
        n += 1
        if not target.exists():
            bad.append(f"broken link: {m.group(1)}")
        elif m.group(2) and m.group(2) not in heading_anchors(target.read_text()):
            bad.append(f"no heading #{m.group(2)} in {m.group(1)}")
    for b in bad:
        print(b)
    print(f"{md}: {'FAIL' if bad else 'PASS'} ({n} anchors, {len(bad)} problems)")
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check-paths", metavar="MD", help="check anchors and links in a Markdown page instead of rendering")
    args = ap.parse_args(argv)
    if args.check_paths:
        return check_paths(args.check_paths)
    for target in TARGETS:
        render(*target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
