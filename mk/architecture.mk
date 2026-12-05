# Architecture diagrams (docs/architecture.md): PNG + SVG in docs/img/ from Graphviz sources written by the script.
# Needs the `dot` binary (brew install graphviz); stdlib Python only.
.PHONY: architecture-diagram architecture-check
architecture-diagram:
	$(PYTHON) scripts/render_architecture.py

# Every path:line anchor and relative link on the architecture page must exist.
architecture-check:
	$(PYTHON) scripts/render_architecture.py --check-paths docs/architecture.md
