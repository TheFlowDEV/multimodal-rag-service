pretty:
	uv run ruff check --fix src/
	uv run ruff format src/

validate:
	uv run ruff check src/
	uv run ruff format --check src/

test:
	uv run pytest