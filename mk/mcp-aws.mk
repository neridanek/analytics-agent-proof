# mcp-aws: offline targets (package, local server). The AWS run is `mcp-aws-run` and needs CONFIRM=1 and the
# aap-deploy profile; CI never calls it.
.PHONY: mcp-aws-seed mcp-aws-package mcp-aws-serve mcp-aws-check mcp-aws-run
mcp-aws-seed: venv
	PYTHONPATH=src:. $(PY) -m mcp_aws.seed build/warehouse.duckdb

mcp-aws-package: mcp-aws-seed
	PYTHONPATH=src:. $(PY) -m mcp_aws.package --db build/warehouse.duckdb

mcp-aws-serve: mcp-aws-seed
	PYTHONPATH=src:. $(PY) -m mcp_aws.server --db build/warehouse.duckdb

mcp-aws-check: venv
	PYTHONPATH=src:. $(PY) -m mcp_aws.runner check

mcp-aws-run: mcp-aws-seed
	PYTHONPATH=src:. $(PY) -m mcp_aws.runner run --db build/warehouse.duckdb --items $(ITEMS)
