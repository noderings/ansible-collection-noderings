# Local checks. `make check` runs what works from a plain checkout; the full gate is
# `ansible-test sanity`, which needs the ansible_collections/noderings/cloud layout (see AGENTS.md).
# Setup once:  python3 -m venv .venv && .venv/bin/pip install -r tests/unit/requirements.txt ansible-core ruff==0.17.6
RUFF_VERSION := 0.17.6
PYTHON := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
# Pinned Ruff: the repo venv first, then uvx, then whatever is on PATH.
RUFF := $(if $(wildcard .venv/bin/ruff),.venv/bin/ruff,$(if $(shell command -v uvx),uvx ruff@$(RUFF_VERSION),ruff))
# ansible_collections/noderings/cloud link to this checkout, so the unit tests can import the collection.
COLLECTIONS := tests/output/collections
LINK := $(COLLECTIONS)/ansible_collections/noderings/cloud

.PHONY: check lint test fmt sanity hooks

check: lint test ## lint and unit tests; changes no files

lint: ## Ruff rules from ruff.toml on plugins/ and tests/unit
	$(RUFF) check

fmt: ## apply Ruff's safe fixes (import order, pyupgrade); layout is checked by ansible-test pep8
	$(RUFF) check --fix

test: $(LINK) ## unit tests; needs ansible-core and pytest for $(PYTHON)
	cd $(LINK) && PYTHONPATH=$(CURDIR)/$(COLLECTIONS) $(abspath $(PYTHON)) -m pytest -q -p no:cacheprovider tests/unit

$(LINK):
	mkdir -p $(dir $(LINK))
	ln -sfn $(CURDIR) $(LINK)

sanity: ## the full gate, as CI runs it; only works in an ansible_collections/noderings/cloud checkout
	ansible-test sanity --docker -v

hooks: ## run the lint before every git push
	git config core.hooksPath .githooks
