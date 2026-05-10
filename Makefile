.PHONY: install test test-unit lint build dev down

install:
	python -m pip install -e packages/shared-contracts
	python -m pip install -e packages/shared-utils
	python -m pip install -e services/ingestion-service
	python -m pip install -e services/retrieval-service
	python -m pip install -e services/backend-api

test:
	pytest packages/ services/ -v --tb=short -m "not e2e"

test-unit:
	pytest packages/ services/ -v --tb=short -k "not integration and not e2e"

lint:
	ruff check packages/ services/
	mypy packages/shared-contracts/src packages/shared-utils/src \
	     services/ingestion-service/src \
	     services/retrieval-service/src \
	     services/backend-api/src

build:
	docker compose build

dev:
	docker compose up -d

down:
	docker compose down -v
