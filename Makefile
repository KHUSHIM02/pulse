.PHONY: install run test lint up down

install:
	pip install -r requirements-dev.txt

run:
	uvicorn app.main:create_app --factory --reload --port 8080

test:
	pytest -q

lint:
	ruff check . && ruff format --check .

up:
	./scripts/local-up.sh

down:
	kind delete cluster --name pulse
