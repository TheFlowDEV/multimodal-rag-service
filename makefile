pretty:
	uv run ruff check --fix src/ tests/
	uv run ruff format src/ tests/

validate:
	uv run ruff check src/ tests/
	uv run ruff format --check src/ tests/
	uv run mypy src/ tests/

test:
	uv run pytest tests/