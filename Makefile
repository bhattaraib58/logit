RUFF := uvx ruff@0.12.11
PYTHON_PATHS := src tests scripts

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

.PHONY: release
export VERSION
release:
	@set -eu; \
	echo "$$VERSION" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$$' || { echo "Use make release VERSION=X.Y.Z"; exit 1; }; \
	test "$$(git branch --show-current)" = main && test -z "$$(git status --porcelain)" || { echo "Release from a clean main branch"; exit 1; }; \
	uv lock --check; \
	test "$$(uv version --short)" = "$$VERSION" || { echo "Update the project version first"; exit 1; }; \
	tag="v$$VERSION"; \
	if git show-ref --verify --quiet "refs/tags/$$tag"; then \
		test "$$(git rev-parse "$$tag^{commit}")" = "$$(git rev-parse HEAD)" || { echo "Tag already used by another commit"; exit 1; }; \
	else git tag -a "$$tag" -m "Release Logit $$VERSION"; fi; \
	git push --atomic origin main "refs/tags/$$tag"
