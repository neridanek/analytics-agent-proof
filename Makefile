# analytics-agent-proof: offline targets (tests, lint, result cards). CI runs exactly these, on recorded model
# answers, with no account, no secret and no model. Module targets live in mk/<module>.mk.
PYTHON ?= python3
VENV   ?= .venv
PY     := $(VENV)/bin/python
export PYTHONDONTWRITEBYTECODE := 1
SHELL  := /bin/bash
.SHELLFLAGS := -eo pipefail -c

.PHONY: venv test lint cards-check
venv: $(VENV)/.installed
$(VENV)/.installed: requirements.txt
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install -q --disable-pip-version-check -r requirements.txt
	touch $@

# DuckDB threads for the tests (read by aap.duck); `make test AAP_DUCKDB_THREADS=8` lifts the limit
test: venv
	AAP_DUCKDB_THREADS=$(or $(AAP_DUCKDB_THREADS),2) $(PY) -m pytest -q

lint: venv
	$(PY) -m ruff check .

cards-check: venv
	$(PY) -m aap.card check

-include mk/*.mk
