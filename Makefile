# wi-hospital-quality-bi task runner. One target per pipeline stage (BUILD_SPEC.md §12).
# Python runs from the project venv (.venv, created by `make venv`). SQL Server runs in Docker (`make up`).
SHELL := /bin/bash
.SHELLFLAGS := -o pipefail -ec
.DEFAULT_GOAL := help

VENV    ?= .venv
PY      := $(VENV)/bin/python
PIP     := $(VENV)/bin/pip
HQBI    := PYTHONPATH=src $(PY) -m hqbi
COMPOSE ?= docker compose
# RELEASE given on the command line or in the environment wins over the value in .env: make lets a
# makefile assignment override the environment, so `RELEASE=1 make test` would otherwise be undone by .env.
ifneq ($(filter environment command line,$(origin RELEASE)),)
ENV_RELEASE := $(RELEASE)
endif
RELEASE ?= 0
export RELEASE

# .env (gitignored) supplies ACCEPT_EULA, MSSQL_SA_PASSWORD and the HQBI_DB_* connection values.
-include .env
ifdef ENV_RELEASE
RELEASE := $(ENV_RELEASE)
endif
export

.PHONY: help venv up down ingest profile load transform test fixtures seedmap worksheet seedmap-apply export findings query preview screenshots media all clean lint-ci

help: ## list targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

VENV_STAMP := $(VENV)/.installed
venv: $(VENV_STAMP) ## create the virtualenv and install pinned dependencies
$(VENV_STAMP): requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install -q --upgrade pip
	$(PIP) install -q -r requirements.txt
	@touch $@

up: venv ## start SQL Server via docker compose and wait until it accepts connections
	$(COMPOSE) up -d --wait
	$(HQBI) wait-db

down: ## stop SQL Server (the data volume is kept)
	$(COMPOSE) down

ingest: venv ## resolve and download the CMS datasets to data/raw/, write data/manifest.json
	$(HQBI) ingest

profile: venv ## write docs/DATA_PROFILE.md from the raw files
	$(HQBI) profile

load: venv ## land the raw CSVs into the raw schema (HQBI_SOURCE=fixtures loads data/fixtures/)
	$(HQBI) load

transform: venv ## run the sql/ files in lexical order (stg -> dw -> mart)
	$(HQBI) transform

test: venv ## run the pytest suite (RELEASE=1 enforces the release-only checks)
	$(PY) -m pytest -q

fixtures: venv ## write small real slices of the raw files to data/fixtures/
	$(HQBI) fixtures

seedmap: venv ## rebuild data/seed/health_system_map.csv (stg.hgi + AHRQ linkage + overrides); rerun load+transform after
	$(HQBI) seedmap

worksheet: venv ## write private/H2_REVIEW.csv, the health-system review worksheet (WS=path overrides); needs a full load
	$(HQBI) seedmap --worksheet $(WS)

seedmap-apply: venv ## merge the worksheet's decisions into the overrides and rebuild the map; then load+transform
	$(HQBI) seedmap --apply-worksheet $(WS)

export: venv ## export the mart views to exports/*.csv
	$(HQBI) export

findings: venv ## regenerate docs/FINDINGS.md from query output
	$(HQBI) findings

preview: venv ## write bi/preview/index.html, the rendered dashboard preview, from exports/ (no database needed)
	$(HQBI) preview

screenshots: venv ## render the preview's three pages to bi/screenshots/*.png with a headless Chrome (CHROME=/path overrides)
	$(HQBI) screenshots $(if $(CHROME),--chrome $(CHROME),)

media: venv ## render docs/media/*.html (the social preview card, the architecture slide) to PNG beside the source with a headless Chrome (CHROME=/path overrides)
	$(HQBI) media $(if $(CHROME),--chrome $(CHROME),)

query: venv ## run one catalog query standalone: make query Q=Q08 [LIMIT=20]
	$(if $(Q),,$(error usage: make query Q=Q08 [LIMIT=20]; the catalog is sql/queries/))
	$(HQBI) query $(Q) $(if $(LIMIT),--limit $(LIMIT),)

all: up ingest load transform test export preview findings ## full rebuild, end to end

clean: ## remove caches (keeps data/raw/ and the venv)
	rm -rf .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

lint-ci: venv ## parse the compose files, the CI workflow and the config files as YAML
	$(PY) -m pytest -q tests/test_yaml_lint.py
