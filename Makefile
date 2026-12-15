# `make` sets up everything this machine supports (safe to re-run). Then ask your AI agent to edit a video.
.DEFAULT_GOAL := setup
.PHONY: setup test

setup:
	scripts/setup.sh

test:
	.venv/bin/ruff check reelstudio tests
	./reel docs --check
	.venv/bin/python -m pytest -q
	cd renderer && npm run typecheck
