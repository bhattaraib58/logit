RUFF := uvx ruff@0.12.11
PYTHON_PATHS := src tests

.PHONY: lint format format-check

lint:
	$(RUFF) check $(PYTHON_PATHS)

format:
	$(RUFF) check --select I --fix $(PYTHON_PATHS)
	$(RUFF) format $(PYTHON_PATHS)

format-check:
	$(RUFF) check --select I $(PYTHON_PATHS)
	$(RUFF) format --check $(PYTHON_PATHS)

.PHONY: setup typecheck test coverage check build hooks

setup:
	uv sync --locked

typecheck:
	uvx pyright@1.1.405 --pythonpath .venv/bin/python

test:
	uv run --locked pytest -q

coverage:
	uv run --locked --with "coverage>=7.6,<8" coverage run --branch --source=logit -m pytest -q
	uv run --locked --with "coverage>=7.6,<8" coverage report -m

check: lint format-check typecheck test

build:
	uv build

hooks:
	uvx pre-commit install --install-hooks
