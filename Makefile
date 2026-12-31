# config-renovate's own targets. Same entrypoint as every repo (D63): `make` lists them. Pure
# config, no devcontainer: the validator is pinned and fetched by npx, here and in CI alike.
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c
MAKEFLAGS += --no-builtin-rules --no-print-directory
.DEFAULT_GOAL := help
.PHONY: help lint release repo-check repo-apply
# One pinned Node for every npx here and in CI (the host's may be older than Renovate supports),
# with its own npm cache so native modules built for another Node are never reused.
# devkit-core's `dk` (behaviour: `make release`), pinned by commit with its tag in the comment;
# renovate.json5's git-tags manager bumps both.
# renovate: datasource=git-tags depName=Richard-Lynch/devkit-core packageName=https://github.com/Richard-Lynch/devkit-core version=v0.12.0
DEVKIT_CORE_REF := 8836e6c4a3ba071d935b642c8c90cd3c6cb2f435
export NPX := uvx --from nodejs-wheel==24.19.0 npx --yes --cache $(HOME)/.cache/config-renovate/npm

help: ## list targets (`make` alone)
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 14

lint: ## Renovate's validator over the presets, then real Renovate resolving them (what CI runs); REF=vX.Y.Z resolves that release
	$(NPX) --package renovate@44.257.5 -- renovate-config-validator --strict --no-global default.json5 project.json5 renovate.json5
	python3 tools/owner.py check
	python3 -m unittest discover -s tools -p 'test_*.py'
	python3 tools/resolve_presets.py $(REF)

release: ## host: tag a green main whose presets changed (devkit-core's `dk release tag`): VERSION=vX.Y.Z [ARGS=--dry-run]
	$(if $(VERSION),,$(error VERSION is required, e.g. make release VERSION=v1.0.0))
	uvx --from git+https://github.com/Richard-Lynch/devkit-core@$(DEVKIT_CORE_REF)#subdirectory=python --python 3.14 dk release tag $(VERSION) $(ARGS)

repo-check: ## diff GitHub's rulesets and settings against .github/ (read-only)
	@python3 tools/repo.py check

repo-apply: ## make GitHub's rulesets and settings match .github/ (admin)
	@python3 tools/repo.py apply
