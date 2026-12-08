# docflow-engine developer commands. Run `make help` for the list.
SHELL := /bin/bash
.DEFAULT_GOAL := help

COMPOSE     := docker compose
COMPOSE_DEV := $(COMPOSE) -f docker-compose.yml -f docker-compose.dev.yml

.PHONY: help setup dev dev-backend dev-frontend test test-backend test-frontend \
        lint lint-backend lint-frontend format build docker-build docker-up docker-down \
        docker-dev docker-logs seed-examples e2e clean

help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage: make \033[36m<target>\033[0m\n\n"} \
	  /^[a-zA-Z_-]+:.*##/ { printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

setup: ## Install backend (uv) and frontend (npm) dependencies
	cd backend && uv sync --locked
	cd frontend && npm ci
	@test -f .env || cp .env.example .env
	@$(MAKE) --no-print-directory seed-examples

seed-examples: ## Generate the synthetic sample images into examples/sample_images/
	cd backend && uv run python ../examples/generate_samples.py

e2e: ## End-to-end check of a RUNNING stack: make e2e [URL=http://localhost:8080]
	python3 examples/smoke_test.py $(or $(URL),http://localhost:8000)

dev: ## Run backend (:8000) and frontend (:5173) with hot reload
	@trap 'kill 0' INT TERM EXIT; \
	  $(MAKE) --no-print-directory dev-backend & \
	  $(MAKE) --no-print-directory dev-frontend & \
	  wait

dev-backend: ## Run only the FastAPI backend with auto-reload
	cd backend && uv run uvicorn docflow.main:app --reload --port 8000 \
	  --reload-dir docflow --reload-dir plugins

dev-frontend: ## Run only the Vite dev server
	cd frontend && npm run dev

test: test-backend test-frontend ## Run backend tests + frontend type checks

test-backend: ## Run pytest
	cd backend && uv run pytest

test-frontend: ## Type-check the frontend (tsc strict)
	cd frontend && npm run typecheck

lint: lint-backend lint-frontend ## Lint everything

lint-backend: ## Ruff lint + format check
	cd backend && uv run ruff check . ../examples && uv run ruff format --check . ../examples

lint-frontend: ## ESLint
	cd frontend && npm run lint

format: ## Auto-fix and format backend code
	cd backend && uv run ruff check --fix . ../examples && uv run ruff format . ../examples

build: ## Production build of the frontend
	cd frontend && npm run build

docker-build: ## Build production images
	$(COMPOSE) build

docker-up: ## Start the full stack in the background (http://localhost:8080)
	$(COMPOSE) up -d --build
	@echo "docflow is starting at http://localhost:$${FRONTEND_PORT:-8080}"

docker-down: ## Stop the stack (keeps the artifacts volume)
	$(COMPOSE) down

docker-dev: ## Start the hot-reload stack (http://localhost:5173)
	$(COMPOSE_DEV) up --build

docker-logs: ## Tail container logs
	$(COMPOSE) logs -f

clean: ## Remove caches, build output and local artifact storage
	rm -rf backend/.data backend/.pytest_cache backend/.ruff_cache frontend/dist
	find backend -name __pycache__ -type d -prune -exec rm -rf {} +
