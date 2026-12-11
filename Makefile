PYTHON ?= python
.PHONY: setup data reference repair review risk tools classifier rebalancing backtest phase8 governance test lint api web all contracts train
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
reference:
	$(PYTHON) scripts/fetch_reference.py
repair:
	$(PYTHON) scripts/repair_latest_features.py
risk:
	$(PYTHON) scripts/build_risk_report.py
tools:
	$(PYTHON) scripts/build_tool_artifacts.py
classifier:
	$(PYTHON) scripts/build_classifier_artifacts.py
rebalancing:
	$(PYTHON) scripts/build_rebalancing_fixtures.py
backtest:
	$(PYTHON) scripts/build_backtest.py
phase8:
	$(PYTHON) scripts/build_phase8.py
governance:
	$(PYTHON) scripts/build_governance_fixtures.py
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
	$(PYTHON) scripts/train.py
	$(PYTHON) scripts/check_ml_features.py
	$(PYTHON) scripts/build_classifier_artifacts.py

release:
	$(PYTHON) scripts/build_release.py
verify-release:
	$(PYTHON) scripts/verify_release.py
reproduce:
	$(PYTHON) scripts/build_backtest.py
	$(PYTHON) scripts/build_phase8.py
	$(PYTHON) scripts/compare_reproduction.py
deploy:
	docker compose up --build --wait --wait-timeout 300
