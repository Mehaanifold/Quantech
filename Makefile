PYTHON ?= python
.PHONY: setup data review risk test lint api web all contracts train
setup:
	$(PYTHON) -m pip install -r requirements.lock
	cd frontend && npm ci
contracts:
	cd backend && $(PYTHON) -m quantech.api.main
	cd frontend && npm run types
data:
	$(PYTHON) scripts/data_audit.py
review:
	$(PYTHON) scripts/review_data.py
risk:
	$(PYTHON) scripts/build_risk_report.py
test:
	cd backend && $(PYTHON) -m pytest
lint:
	$(PYTHON) -m ruff check --config backend/pyproject.toml backend scripts
	$(PYTHON) -m mypy --config-file backend/pyproject.toml
api:
	$(PYTHON) -m uvicorn quantech.api.main:app --app-dir backend
web:
	cd frontend && npm run dev
all:
	$(PYTHON) scripts/dev.py
train:
	@echo Training becomes available in Phase 4.
