# Outil d'évaluation de sociétés privées belges — commandes de développement
#   make install   installe les dépendances (backend : venv Python 3.12 ; frontend : npm)
#   make dev       lance l'API (http://127.0.0.1:8000) et l'interface (http://localhost:5173)
#   make test      tests backend (pytest) + frontend (vitest)
#   make lint      ruff + mypy --strict + eslint + tsc
#   make codes     régénère le référentiel des codes BNB depuis les modèles officiels

SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
PY := $(BACKEND)/.venv/bin/python
PYTHON312 ?= python3.12

.PHONY: install install-backend install-frontend dev dev-backend dev-frontend test test-backend \
        test-frontend lint lint-backend lint-frontend codes clean

install: install-backend install-frontend

install-backend:
	@if [ ! -x $(PY) ]; then \
	  if command -v uv >/dev/null; then uv venv -q --python $(PYTHON312) $(BACKEND)/.venv; \
	  else $(PYTHON312) -m venv $(BACKEND)/.venv; fi; fi
	@if command -v uv >/dev/null; then uv pip install -q --python $(PY) -e "$(BACKEND)[dev]"; \
	  else $(PY) -m pip install -q -e "$(BACKEND)[dev]"; fi

install-frontend:
	cd $(FRONTEND) && npm install --no-audit --no-fund

dev:
	@trap 'kill 0' EXIT INT TERM; \
	  $(MAKE) --no-print-directory dev-backend & \
	  $(MAKE) --no-print-directory dev-frontend & \
	  wait

dev-backend:
	cd $(BACKEND) && .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

dev-frontend:
	cd $(FRONTEND) && npx vite --host 127.0.0.1 --port 5173

test: test-backend test-frontend

test-backend:
	cd $(BACKEND) && .venv/bin/pytest --cov=app --cov-report=term-missing:skip-covered

test-frontend:
	cd $(FRONTEND) && npx vitest run

lint: lint-backend lint-frontend

lint-backend:
	cd $(BACKEND) && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy app tests

lint-frontend:
	cd $(FRONTEND) && npx eslint . && npx tsc --noEmit

codes:
	python3 -I tools/extraire_codes_modeles.py reference/bnb reference/bnb/codes_modeles.csv
	python3 -I tools/generer_codes_bnb.py

clean:
	rm -rf $(BACKEND)/.pytest_cache $(BACKEND)/.mypy_cache $(BACKEND)/.ruff_cache $(FRONTEND)/dist
