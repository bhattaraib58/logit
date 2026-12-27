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
