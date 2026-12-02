.PHONY: sync lint format test check data data-offline build boundaries wards climate mart verify all clean api ui dev up image bench report worker

sync:
	uv sync --all-groups

lint:
	uv run ruff check .

format:
	uv run ruff format .

test:
	uv run pytest

check: lint test

# One command: acquire every catalogued source, then build the mart.
# Stages reuse cached raw inputs, so a warm run does no network I/O.
data:
	uv run climate-resilience data

# Verify the cache only. No network, no build. Used when offline and in CI.
data-offline:
	uv run climate-resilience data --offline

# Rebuild derived outputs from already-acquired inputs.
build:
	uv run climate-resilience mart

boundaries:
	uv run climate-resilience boundaries

wards:
	uv run climate-resilience wards

climate:
	uv run climate-resilience climate

mart:
	uv run climate-resilience mart

# Everything: database, mart check, API, interface. Ctrl-C stops the API too.
# Ports are configuration because they collide:
#   CRP_DB_PORT=5434 CRP_API_PORT=8010 make dev
dev:
	./scripts/dev.sh

# The deployed shape, in containers.
up:
	docker compose up --build db api worker ui

# ECS runs linux/amd64; a laptop on Apple silicon builds arm64 by default and
# the task fails to start with an exec format error.
TAG ?= 0.1.0
image:
	docker build --platform linux/amd64 -t crp-app:$(TAG) .

ui:
	uv run streamlit run src/climate_resilience/ui/run.py --server.port 8501

api:
	uv run climate-resilience serve --port 8000

report:
	DYLD_FALLBACK_LIBRARY_PATH=$${DYLD_FALLBACK_LIBRARY_PATH:-/opt/homebrew/lib} \
	  uv run climate-resilience report --scope "ethekwini"

worker:
	uv run climate-resilience worker

bench:
	uv run climate-resilience bench

verify:
	uv run climate-resilience verify
	uv run python scripts/independent_check.py
	uv run climate-resilience catalogue

all: data verify check

clean:
	rm -f data/mart.db
	rm -rf data/raw data/processed data/manifests
