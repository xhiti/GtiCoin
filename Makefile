.DEFAULT_GOAL := help
.PHONY: help install lint format test e2e node peer wallet-install wallet clean

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-15s %s\n", $$1, $$2}'

install: ## Install the node with development tools into the active environment
	python -m pip install -e ".[dev]"

lint: ## Lint, check formatting and type-check the node
	ruff check .
	ruff format --check .
	mypy

format: ## Apply the code style
	ruff check --fix .
	ruff format .

test: ## Run the node's tests with coverage
	python -m pytest --cov

e2e: ## Start three real nodes, send, mine and check that they agree
	python scripts/e2e.py

node: ## Run a development node on port 5000 with sample blocks
	aquila node --network dev --port 5000 --wallet .aquila/node-5000.pem --demo-data

peer: ## Run a second development node on port 5001 that joins the first
	aquila node --network dev --port 5001 --wallet .aquila/node-5001.pem --peer http://127.0.0.1:5000 --cors-origin http://localhost:5174

wallet-install: ## Install the web wallet's dependencies
	cd frontend && npm ci

wallet: ## Run the web wallet on http://localhost:5173
	cd frontend && npm run dev

clean: ## Remove caches and build output
	rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage htmlcov build dist frontend/dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
