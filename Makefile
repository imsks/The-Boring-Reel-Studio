# Reel Editing Studio shortcuts. `make` lists them; model evals are explained in docs/TECHNICAL.md §13.
PY ?= python3
CASE ?= real-projects-32s
MODEL ?= claude-sonnet-5.5
# one model per vendor and size; MODELS=all runs every model Copilot lets you pick (see `make models`)
MODELS ?= claude-opus-5.5 claude-sonnet-5.5 claude-haiku-5.5 gpt-6.2-sol gpt-6-luna gemini-4-neon gemini-3.8-flash grok-4.7 mai-code-2
VIDEO ?=

.DEFAULT_GOAL := help
.PHONY: help setup tokens estimate models eval eval-all eval-manual collect judge rate report

help: ## list these commands
	@awk -F':.*## ' '/^[a-z-]+:.*## /{printf "  make %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## install everything on this Mac (tools/setup.sh)
	tools/setup.sh

tokens: ## tokens and $ per edited video
	$(PY) tools/tokens.py report

estimate: ## what a new edit will need: make estimate VIDEO=~/Downloads/my-video.mp4
	$(PY) tools/tokens.py estimate $(VIDEO) $(foreach m,$(MODELS),--model $(m))

models: ## Copilot models you can evaluate, with their prices
	$(PY) tools/eval.py models

eval-all: ## every model in MODELS edits the test clip (unattended), then judge + report
	$(PY) tools/eval.py batch $(CASE) --models $(MODELS)

eval: ## one model, unattended: make eval MODEL=claude-sonnet-5.5
	$(PY) tools/eval.py run $(CASE) --model $(MODEL)

eval-manual: ## you type the replies yourself: make eval-manual MODEL=...
	$(PY) tools/eval.py start $(CASE) --model $(MODEL)

collect: ## after a manual run: make collect RUN=<run id>
	$(PY) tools/eval.py collect $(RUN)

judge: ## LLM judge for runs not judged yet
	$(PY) tools/eval.py judge --all

rate: ## rate the reels yourself, blind, 1-5
	$(PY) tools/eval.py rate $(CASE)

report: ## rebuild the eval report and open it
	$(PY) tools/eval.py report && open evals/report.html
