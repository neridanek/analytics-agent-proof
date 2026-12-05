import argparse
import sys

from warehouse_data import build as b
from warehouse_data import check, intents
from warehouse_data import generate as g


def main(argv):
    ap = argparse.ArgumentParser(prog="warehouse_data")
    ap.add_argument("command", choices=["build", "questions", "check"])
    ap.add_argument("--seed", type=int, default=g.DEFAULT_SEED)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", default="data")
    a = ap.parse_args(argv)
    if a.command == "build":
        _, info = b.build(a.out, a.seed, a.scale)
        print(info["rows"], info["sha256_total"])
    elif a.command == "questions":
        intents.QUESTIONS_PATH.write_text(intents.render())
        print(f"{len(intents.build_questions())} intents -> {intents.QUESTIONS_PATH}")
    else:
        results, c = check.run(seed=a.seed, scale=a.scale)
        bad = [r["id"] for r in results if not r["equal"]]
        print(c["headline"])
        if bad:
            print("MISMATCH:", ", ".join(bad))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
