.PHONY: install test generate check-dataset run

install:
	uv venv --python python3 .venv
	uv pip install --python .venv/bin/python -r requirements-dev.txt

test:
	.venv/bin/python -m pytest -q

generate:
	.venv/bin/python scripts/generate_invoices.py

check-dataset:
	.venv/bin/python scripts/check_dataset.py

run:
	.venv/bin/uvicorn app.main:app --reload
