# Outil d'évaluation de sociétés privées belges — commandes de développement
#   make install   installe les dépendances (backend : venv Python 3.12 ; frontend : npm)
#   make dev       lance l'API (http://127.0.0.1:8000) et l'interface (http://localhost:5173)
#   make test      tests backend (pytest) + frontend (vitest)
#   make lint      ruff + mypy --strict + eslint + tsc
#   make codes     régénère les référentiels BNB (codes des modèles, correspondance XBRL, listes)
#   make fixtures  télécharge des dépôts publics de test (BCE=...) et régénère les JSON attendus
#   make e2e       test Playwright de bout en bout (parcours complet, base temporaire)

SHELL := /bin/bash
BACKEND := backend
FRONTEND := frontend
PY := $(BACKEND)/.venv/bin/python
PYTHON312 ?= python3.12

.PHONY: install install-backend install-frontend dev dev-backend dev-frontend test test-backend \
        test-frontend lint lint-backend lint-frontend codes fixtures e2e clean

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

# macOS (Homebrew) : WeasyPrint doit trouver pango dans /opt/homebrew/lib pour le rapport PDF
dev-backend:
	cd $(BACKEND) && DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib:/usr/local/lib \
	  .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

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
	$(PY) -I tools/extraire_codes_modeles.py reference/bnb reference/bnb/codes_modeles.csv
	$(PY) -I tools/generer_codes_bnb.py
	$(PY) -I tools/generer_mapping_xbrl.py
	$(PY) -I tools/generer_listes_cbso.py
	$(PY) -I tools/generer_secteurs.py reference/damodaran

# Exemple : make fixtures BCE="0442663260 0688633583"
BCE ?=
fixtures:
	@for b in $(BCE); do $(PY) -I tools/telecharger_depots_cbso.py $$b --depuis 2020 --max 6; done
	$(PY) -I tools/generer_attendus.py

# Navigateur : celui de Playwright (npx playwright install chromium) ou PW_CHROMIUM=/chemin/chrome
e2e:
	cd $(FRONTEND) && npx playwright test --trace off

clean:
	rm -rf $(FRONTEND)/test-results $(FRONTEND)/playwright-report $(BACKEND)/.pytest_cache $(BACKEND)/.mypy_cache $(BACKEND)/.ruff_cache $(FRONTEND)/dist
