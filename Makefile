.PHONY: lint test build

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest -q

build:
	uv build
