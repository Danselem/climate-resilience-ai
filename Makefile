.PHONY: help sync lint format test check data data-offline build boundaries wards climate mart verify all clean api ui dev compose deploy smoke aws-data destroy bench report worker

# Default target: typing `make` should tell you what exists, not install things.
.DEFAULT_GOAL := help
help:
	@echo "Local"
	@echo "  make dev          start database, API and interface (Ctrl-C stops them)"
	@echo "  make data         download every dataset and build the mart"
	@echo "  make verify       catalogue checksums + independent recounts"
	@echo "  make check        lint + tests"
	@echo "  make compose      run the stack in containers"
	@echo ""
	@echo "AWS  (infra/ is Terraform; scripts/aws_deploy.sh does the rest)"
	@echo "  make deploy       preflight, secret, image, deploy"
	@echo "  make aws-data     load the mart into RDS, then close the database"
	@echo "  make smoke        end-to-end checks against the load balancer"
	@echo "  make destroy      empty ECR, then terraform destroy"
	@echo ""
	@echo "Ports are configuration: CRP_DB_PORT=5434 CRP_API_PORT=8010 make dev"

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

# Everything local: database, mart check, API, interface. Ctrl-C stops the API.
# Ports are configuration because they collide:
#   CRP_DB_PORT=5434 CRP_API_PORT=8010 make dev
dev:
	./scripts/dev.sh

# The deployed shape, locally, in containers. Named `compose`, not `up`: "up"
# reads like deploy, and that ambiguity is why a UI once pointed at the wrong API.
compose:
	docker compose up --build db api worker ui

# --- AWS ---------------------------------------------------------------
# All logic lives in scripts/aws_deploy.sh. These are the names, not the work:
# Terraform owns resources, the script owns everything that is not a resource.

deploy:
	./scripts/aws_deploy.sh all

aws-data:
	./scripts/aws_deploy.sh data --yes

smoke:
	./scripts/aws_deploy.sh smoke

destroy:
	./scripts/aws_deploy.sh destroy --yes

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
