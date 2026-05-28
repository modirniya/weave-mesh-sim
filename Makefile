.PHONY: install test lint coverage all-scenarios clean

install:
	python3 -m venv .venv
	.venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest

test-fast:
	.venv/bin/pytest -m "not slow"

lint:
	.venv/bin/ruff check .

coverage:
	.venv/bin/pytest --cov=mesh --cov=sim --cov-report=term-missing

all-scenarios:
	.venv/bin/python -m sim.run_all

clean:
	rm -rf .pytest_cache .hypothesis .ruff_cache htmlcov .coverage
	find . -type d -name __pycache__ -exec rm -rf {} +
