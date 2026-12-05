"""Build the Lambda zip: this package (without the SDK server), sqlglot and duckdb for Linux arm64, the database.

  python -m mcp_aws.package --db build/warehouse.duckdb --out infra/aws/build/mcp-aws.zip

Dependencies come from `pip download`-style install with --platform manylinux_2_28_aarch64 (duckdb 2.x wheels) and manylinux2014_aarch64 --only-binary=:all:
at the versions pinned in requirements.txt; the zip is built at fixed timestamps, so the same inputs give the same
bytes (terraform then sees no change).
"""

import argparse
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE = ("__init__.py", "gate.py", "tools.py", "handler.py")
PINNED = ("duckdb", "sqlglot")
LAMBDA_PYTHON = "3.13"
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def pins():
    out = []
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        name = line.split("==")[0].strip().lower()
        if name in PINNED:
            out.append(line.strip())
    assert len(out) == len(PINNED), f"requirements.txt must pin {PINNED}"
    return out


def install_cmd(target):
    return [
        sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-deps",
        "--platform", "manylinux_2_28_aarch64", "--platform", "manylinux2014_aarch64", "--python-version", LAMBDA_PYTHON, "--implementation", "cp",
        "--only-binary=:all:", "--target", str(target), *pins(),
    ]  # fmt: skip


def metrics_json(path):
    """{name: {description, sql}} for every metric of semantics/metrics.yml that is one plain SELECT (all-time value);
    target_attainment joins a sub-select per region and month and is not served as a scalar metric."""
    import yaml

    out = {}
    for name, m in yaml.safe_load(Path(path).read_text())["metrics"].items():
        if m["from"].lstrip().startswith("("):
            continue
        out[name] = {"description": m["description"],
                     "sql": f"SELECT {m['expression']} AS value FROM {m['from']} WHERE {m['where']}"}  # fmt: skip
    return out


def build(db, out, deps_dir=None, metrics=None):
    """Write the zip; `deps_dir` = an already installed dependency tree (tests), else pip installs for arm64."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        deps = Path(deps_dir) if deps_dir else Path(tmp)
        if deps_dir is None:
            subprocess.run(install_cmd(deps), check=True)
        entries = {f"mcp_aws/{n}": (Path(__file__).parent / n) for n in CODE}
        entries["warehouse.duckdb"] = Path(db)
        extra = {"metrics.json": json.dumps(metrics_json(metrics), indent=1, sort_keys=True).encode()} if metrics else {}
        for p in sorted(deps.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc"):
                entries[p.relative_to(deps).as_posix()] = p
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(entries):
                info = zipfile.ZipInfo(name, FIXED_TIME)
                info.external_attr = 0o644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, entries[name].read_bytes())
            for name, data in extra.items():
                info = zipfile.ZipInfo(name, FIXED_TIME)
                info.external_attr = 0o644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, data)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--metrics", default=str(ROOT / "semantics" / "metrics.yml"))
    ap.add_argument("--out", default=str(ROOT / "infra" / "aws" / "build" / "mcp-aws.zip"))
    a = ap.parse_args(argv)
    print(build(a.db, a.out, metrics=a.metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
