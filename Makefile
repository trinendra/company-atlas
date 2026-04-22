SHELL := /bin/bash
.DEFAULT_GOAL := help

COMPOSE := docker compose -f infra/docker/docker-compose.yml --env-file .env
# Ingest + backfill use the "tools" profile (see apps/ingest in compose).
COMPOSE_TOOLS := $(COMPOSE) --profile tools
CSV ?= $(PWD)/companies_sorted.csv
PY ?= python
EMBEDDER_URL ?= http://embedder:8100
BACKFILL_INDEX ?= companies_all

# ---------- helpers ----------

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z0-9_.-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-24s\033[0m %s\n", $$1, $$2}'

.PHONY: env
env: ## Copy .env.example -> .env if missing
	@test -f .env || cp .env.example .env && echo ".env ready"

# ---------- docker stack ----------

.PHONY: up
up: env ## Start full dev stack (ES, Kibana, Redis, API, embedder, web, obs)
	$(COMPOSE) up -d --build

.PHONY: down
down: ## Stop stack
	$(COMPOSE) down

.PHONY: nuke
nuke: ## Stop stack and remove volumes (DESTRUCTIVE)
	$(COMPOSE) down -v

.PHONY: logs
logs: ## Tail logs
	$(COMPOSE) logs -f --tail=200

.PHONY: ps
ps: ## Show service status
	$(COMPOSE) ps

# ---------- Elasticsearch ----------

.PHONY: es-bootstrap
es-bootstrap: ## Apply ES component + index templates, ILM, aliases
	$(COMPOSE) exec -T api python -m company_atlas_api.cli bootstrap-es

# ---------- ingest ----------

.PHONY: ingest-sample
ingest-sample: ## Ingest a 100k-row sample into ES
	$(COMPOSE_TOOLS) run --rm -v $(CSV):/data/companies.csv ingest \
		ingest --input /data/companies.csv --limit 100000

.PHONY: ingest-full
ingest-full: ## Ingest the full 7M-row dataset into ES
	$(COMPOSE_TOOLS) run --rm -v $(CSV):/data/companies.csv ingest \
		ingest --input /data/companies.csv

.PHONY: backfill-embeddings
backfill-embeddings: env ## Set document embeddings via embedder (optional LIMIT=100000, BACKFILL_INDEX=companies_all; needs up + embedder)
	$(COMPOSE_TOOLS) run --rm --build -e EMBEDDER_URL=$(EMBEDDER_URL) -e ES_HOSTS=http://elasticsearch:9200 ingest \
		backfill-embeddings --index $(BACKFILL_INDEX) \
		$(if $(LIMIT),--limit $(LIMIT),)

# ---------- dev / test ----------

.PHONY: install
install: ## Install Python deps into local .venv (requires uv)
	uv sync --all-packages

.PHONY: lint
lint: ## Ruff + mypy
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy apps

.PHONY: fmt
fmt: ## Auto-format
	uv run ruff check --fix .
	uv run ruff format .

.PHONY: test
test: ## Run unit tests
	uv run pytest -q apps/api/tests apps/ingest/tests apps/embedder/tests

.PHONY: test-integration
test-integration: ## Run integration tests (requires docker)
	uv run pytest -q -m integration apps/api/tests

.PHONY: load
load: ## Run k6 load scenario (60 rps search + 60 rps filter)
	@command -v k6 >/dev/null 2>&1 || (echo "k6 is not installed. Install it (macOS: brew install k6) then retry." && exit 1)
	k6 run infra/k6/search_and_filter_parallel.js

# ---------- UI ----------

.PHONY: web-dev
web-dev: ## Run Next.js dev server
	cd apps/web && pnpm install && pnpm dev
