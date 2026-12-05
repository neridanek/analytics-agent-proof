"""python -m tracing_cost table <spans.jsonl>   offline cost and latency table
python -m tracing_cost run | card   stage B: real sql-agent traces to Langfuse, card
python -m tracing_cost export <spans.jsonl>  send to Langfuse Cloud with keychain keys, then read back (stage B)"""

import json
import sys

from langfuse import Langfuse

from aap import trace
from aap.budget import Ledger
from tracing_cost import cost, export, keys, readback


def main(argv):
    if argv[:1] in (["run"], ["card"]) and len(argv) == 1:
        from tracing_cost import run

        return run.main(argv[0])
    if len(argv) != 2 or argv[0] not in ("table", "export"):
        print(__doc__)
        return 2
    spans = trace.read(argv[1])
    if argv[0] == "table":
        print(json.dumps(cost.cost_table(spans), indent=2, sort_keys=True))
        return 0
    k = keys.read_keys()
    client = Langfuse(public_key=k["public_key"], secret_key=k["secret_key"], base_url=k["base_url"])
    try:
        sent = export.export(spans, client, Ledger("tracing-cost"))
        print(json.dumps({x: sent[x] for x in sent if x != "ids"}))
        res = readback.compare(spans, client)
        print(json.dumps(res, indent=2, sort_keys=True))
        return 0 if res["equal"] else 1
    finally:
        client.shutdown()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
