# warehouse-data: synthetic warehouse, metrics, question set. Offline, no model, no cloud.
WD := PYTHONPATH=src:. $(PY) -m warehouse_data
.PHONY: warehouse-data-build warehouse-data-questions warehouse-data-check
warehouse-data-build: venv
	$(WD) build --out data

warehouse-data-questions: venv
	$(WD) questions

# builds twice (determinism), runs every truth_sql against the oracle, writes manifest, check report and card
warehouse-data-check: venv
	$(WD) check
