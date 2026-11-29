# config-renovate's own targets. Same entrypoint as every repo (D63): `make` lists them. Pure
# config, no devcontainer: the validator is pinned and fetched by npx, here and in CI alike.
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
MAKEFLAGS += --no-builtin-rules --no-print-directory
.DEFAULT_GOAL := help
.PHONY: help lint repo-check repo-apply

help: ## list targets (`make` alone)
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

lint: ## Renovate's validator over the presets, then real Renovate resolving them (what CI runs)
	npx --yes --package renovate@44.257.5 -- renovate-config-validator --strict --no-global default.json5 project.json5 renovate.json5
	python3 tools/resolve_presets.py

repo-check: ## diff GitHub's rulesets and settings against .github/ (read-only)
	@python3 tools/repo.py check

repo-apply: ## make GitHub's rulesets and settings match .github/ (admin)
	@python3 tools/repo.py apply
