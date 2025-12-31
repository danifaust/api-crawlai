.PHONY: format lint test build

format:
	poetry run ruff format .

lint:
	poetry run ruff check .
	poetry run mypy mycrawler

test:
	poetry run pytest

build:
	poetry build
