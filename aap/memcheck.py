"""Memory check before a local llama-server starts: `python -m aap.memcheck --gguf <path>`.

Exits 1 when free memory is below 1.3 x the GGUF size or swap is more than 50% used; AAP_SKIP_MEMCHECK=1 skips it.
A reading that cannot be taken is a warning, not a block. macOS: `memory_pressure`, `sysctl`; Linux: /proc/meminfo.
"""

import argparse
import os
import platform
import re
import subprocess
import sys

HEADROOM = 1.3
MAX_SWAP_USED = 0.5
UNITS = {"K": 1024, "M": 1024**2, "G": 1024**3}


def _run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=True).stdout


def read_darwin(run=_run):
    """(free_bytes, swap_used_fraction); either is None when it cannot be read."""
    free = swap = None
    try:
        pct = int(re.search(r"free percentage:\s*(\d+)%", run("memory_pressure")).group(1))
        free = pct / 100 * int(run("sysctl", "-n", "hw.memsize"))
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        pass
    try:
        m = re.search(r"total = ([\d.]+)([KMG]).*?used = ([\d.]+)([KMG])", run("sysctl", "-n", "vm.swapusage"))
        total, used = float(m.group(1)) * UNITS[m.group(2)], float(m.group(3)) * UNITS[m.group(4)]
        swap = used / total if total else 0.0
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        pass
    return free, swap


def read_linux(path="/proc/meminfo"):
    try:
        kb = {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+) kB", open(path).read(), re.M)}
    except (OSError, ValueError):
        return None, None
    free = kb["MemAvailable"] * 1024 if "MemAvailable" in kb else None
    swap = (kb["SwapTotal"] - kb["SwapFree"]) / kb["SwapTotal"] if kb.get("SwapTotal") and "SwapFree" in kb else (
        0.0 if kb.get("SwapTotal") == 0 else None)
    return free, swap


def read_memory():
    return read_darwin() if platform.system() == "Darwin" else read_linux()


def check(gguf_bytes, free, swap):
    """(problems, warnings) for one reading."""
    problems, warnings = [], []
    need = gguf_bytes * HEADROOM
    if free is None:
        warnings.append("could not read free memory; not checking it")
    elif free < need:
        problems.append(f"free memory {free / 1024**3:.1f} GB is below {need / 1024**3:.1f} GB "
                        f"(model {gguf_bytes / 1024**3:.1f} GB x {HEADROOM})")
    if swap is None:
        warnings.append("could not read swap use; not checking it")
    elif swap > MAX_SWAP_USED:
        problems.append(f"swap is {swap:.0%} used (limit {MAX_SWAP_USED:.0%})")
    return problems, warnings


def main(argv=None, reader=read_memory):
    ap = argparse.ArgumentParser(prog="aap.memcheck")
    ap.add_argument("--gguf", required=True)
    args = ap.parse_args(argv)
    if os.environ.get("AAP_SKIP_MEMCHECK") == "1":
        print("memcheck: skipped (AAP_SKIP_MEMCHECK=1)")
        return 0
    try:
        size = os.path.getsize(args.gguf)
    except OSError:
        print(f"memcheck warning: cannot read the size of {args.gguf}; not checking memory", file=sys.stderr)
        return 0
    problems, warnings = check(size, *reader())
    for w in warnings:
        print(f"memcheck warning: {w}", file=sys.stderr)
    if problems:
        print("memcheck: refusing to start llama-server, " + "; ".join(problems)
              + ". Close other apps or set AAP_SKIP_MEMCHECK=1 to start anyway.", file=sys.stderr)
        return 1
    print("memcheck: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
