# catalog-retrieval targets. CI runs only test, lint and cards-check (main Makefile) on committed embeddings and
# recordings. Live targets need Docker (local pgvector), fastembed for `embed` and the claude CLI for ab/poison.
CR_COMPOSE := docker compose -f deploy/pgvector/compose.yml
CR         := PYTHONPATH=src:. $(PY) -m catalog_retrieval.run

.PHONY: catalog-retrieval-up catalog-retrieval-down catalog-retrieval-embed catalog-retrieval-recall \
        catalog-retrieval-resolve catalog-retrieval-ab catalog-retrieval-poison catalog-retrieval-card
catalog-retrieval-up:
	$(CR_COMPOSE) up -d --wait

# removes the container and its volume
catalog-retrieval-down:
	$(CR_COMPOSE) down -v

# fastembed is not in requirements.txt (CI never embeds); installed on demand, model cached outside the repo
catalog-retrieval-embed: venv
	$(VENV)/bin/pip install -q --disable-pip-version-check fastembed
	$(CR) embed

catalog-retrieval-recall: venv
	$(CR) recall

catalog-retrieval-resolve: venv
	$(CR) resolve

# needs data/warehouse.duckdb (make warehouse-data-build)
catalog-retrieval-ab: venv
	$(CR) ab

catalog-retrieval-poison: venv
	$(CR) poison

catalog-retrieval-card: venv
	$(CR) card
