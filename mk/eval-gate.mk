# eval-gate targets. Live targets need the warehouse (make warehouse-data-build), `claude` and, for Qwen3-8B, llama.cpp
# with the GGUF outside the repo. CI runs only `eval-gate-ci` (replay of recordings, no model, no account).
EG              := PYTHONPATH=src:. $(PY) -m eval_gate
EG_PORT         ?= 8091
EG_PID          := $(HOME)/.cache/analytics-agent-proof/eval-gate-llama.pid
EG_GGUF         ?= $(HOME)/models/Qwen3-8B-Q4_K_M.gguf
CLAUDE_RUNS     := haiku-ref-1 haiku-ref-2
CANDIDATE_RUNS  := haiku-ref-3 haiku-degraded-1
QWEN_RUNS       := qwen3-8b-1 qwen3-8b-2 qwen3-8b-3

.PHONY: eval-gate-help eval-gate-model-start eval-gate-calibration eval-gate-threshold eval-gate-candidates \
        eval-gate-qwen eval-gate-claude eval-gate-split eval-gate-judge eval-gate-card eval-gate-ci eval-gate-rescore-lenient
eval-gate-help:
	@echo "order: calibration, threshold (commit), candidates, qwen, claude, split (commit), judge, card, ci"

eval-gate-calibration: venv warehouse-data-build
	AAP_LLM=claude-cli AAP_RECORD=1 $(EG) run $(CLAUDE_RUNS)

eval-gate-threshold: venv
	$(EG) threshold

eval-gate-candidates: venv warehouse-data-build
	AAP_LLM=claude-cli AAP_RECORD=1 $(EG) run $(CANDIDATE_RUNS)

eval-gate-claude: venv warehouse-data-build
	AAP_LLM=claude-cli AAP_RECORD=1 $(EG) run claude-ref-1

eval-gate-model-start:
	@$(PYTHON) -m aap.memcheck --gguf $(EG_GGUF)
	@mkdir -p $(dir $(EG_PID))
	@nohup llama-server -m $(EG_GGUF) --host 127.0.0.1 --port $(EG_PORT) -c 8192 -ngl 99 --jinja -np 1 \
	  > $(dir $(EG_PID))eval-gate-llama.log 2>&1 & echo $$! > $(EG_PID)
	@for i in $$(seq 1 90); do curl -sf http://127.0.0.1:$(EG_PORT)/health >/dev/null && echo up && exit 0; sleep 2; done; \
	  echo "llama-server did not come up"; exit 1

eval-gate-qwen: venv warehouse-data-build
	AAP_LLM=llamacpp AAP_LLAMA_URL=http://127.0.0.1:$(EG_PORT) AAP_RECORD=1 $(EG) --workers 1 run $(QWEN_RUNS)

eval-gate-split: venv
	$(EG) split

eval-gate-judge: venv warehouse-data-build
	AAP_LLM=claude-cli AAP_RECORD=1 $(EG) judge dev
	AAP_LLM=claude-cli AAP_RECORD=1 $(EG) judge test

eval-gate-card: venv
	$(EG) card

# post-hoc: adds match_posthoc_lenient to the stored runs of four modules, offline (no model), idempotent
eval-gate-rescore-lenient: venv warehouse-data-build
	$(EG) rescore-lenient

# the gate used by CI: replays recordings of the candidates, exits 1 below the threshold or on a missing recording
eval-gate-ci: venv warehouse-data-build
	AAP_LLM=recorded $(EG) ci

.PHONY: model-stop
model-stop::
	@if [ -f $(EG_PID) ]; then kill $$(cat $(EG_PID)) 2>/dev/null || true; rm -f $(EG_PID); echo "eval-gate llama-server stopped"; else echo "no eval-gate llama-server running"; fi
