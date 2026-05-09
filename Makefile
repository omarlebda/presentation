.PHONY: help install dev api web ingest test fmt lint clean

help:
	@echo "Targets:"
	@echo "  install   - install Python and JS deps"
	@echo "  dev       - run API + web in parallel"
	@echo "  api       - run FastAPI on :8000"
	@echo "  web       - run Next.js on :3000"
	@echo "  ingest    - run analyzer over knowledge-base/ (CLI)"
	@echo "  test      - run pytest"
	@echo "  fmt       - format Python (ruff) and JS (prettier)"
	@echo "  lint      - lint Python (ruff) and JS (eslint)"
	@echo "  clean     - remove caches and build artefacts"

install:
	uv sync
	cd web && npm install

api:
	uv run uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

web:
	cd web && npm run dev

dev:
	@echo "Run 'make api' and 'make web' in two terminals (or use Docker Compose)."

ingest:
	uv run python -m src.cli.ingest --input knowledge-base --name default

test:
	uv run pytest

fmt:
	uv run ruff format src
	cd web && npx prettier --write .

lint:
	uv run ruff check src
	cd web && npx eslint .

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache **/__pycache__ web/.next web/node_modules
