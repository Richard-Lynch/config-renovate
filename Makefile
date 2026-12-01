# config-renovate's own targets. Same entrypoint as every repo (D63): `make` lists them. Pure
# config, no devcontainer: the validator is pinned and fetched by npx, here and in CI alike.
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
MAKEFLAGS += --no-builtin-rules --no-print-directory
.DEFAULT_GOAL := help
.PHONY: help lint test release repo-check repo-apply
# One pinned Node for every npx here and in CI (the host's may be older than Renovate supports),
# with its own npm cache so native modules built for another Node are never reused.
export NPX := uvx --from nodejs-wheel==24.19.0 npx --yes --cache $(HOME)/.cache/config-renovate/npm

help: ## list targets (`make` alone)
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

lint: ## Renovate's validator over the presets, then real Renovate resolving them (what CI runs)
	$(NPX) --package renovate@44.257.5 -- renovate-config-validator --strict --no-global default.json5 project.json5 renovate.json5
	python3 tools/resolve_presets.py

test: ## the release tool's tests (stdlib unittest; what CI runs)
	python3 -m unittest discover --start-directory tools --top-level-directory . --pattern 'test_*.py'

release: ## host: tag a green main whose presets changed: VERSION=vX.Y.Z [ARGS=--dry-run]
	$(if $(VERSION),,$(error VERSION is required, e.g. make release VERSION=v1.4.0))
	@python3 tools/release.py $(VERSION) $(ARGS)

repo-check: ## diff GitHub's rulesets and settings against .github/ (read-only)
	@python3 tools/repo.py check

repo-apply: ## make GitHub's rulesets and settings match .github/ (admin)
	@python3 tools/repo.py apply
