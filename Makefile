.PHONY: lint test build run

lint:
	uv run ruff check .
	uv run ruff format --check .

test:
	uv run pytest -q

build:
	uv build

run:
	uv run recheck-agent
