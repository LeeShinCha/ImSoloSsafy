# 나는 쏠로싸피 모노레포 명령 모음. Windows는 Git Bash 또는 WSL에서 실행한다.
.PHONY: up down logs test lint fmt check schema-check openapi migrate worker app-check

BACKEND := cd backend &&

up:            ## Docker로 PostgreSQL + web + worker 실행 (http://localhost:8000/api/v1/health)
	docker compose up -d --build
	@echo "→ http://localhost:8000/api/v1/health"

down:
	docker compose down

logs:
	docker compose logs -f web worker

test:          ## pytest
	$(BACKEND) uv run pytest

lint:          ## ruff, mypy, import-linter, 마이그레이션 누락, OpenAPI 최신 여부
	$(BACKEND) uv run ruff check .
	$(BACKEND) uv run ruff format --check .
	$(BACKEND) uv run mypy .
	$(BACKEND) uv run lint-imports
	$(BACKEND) uv run python manage.py makemigrations --check --dry-run
	$(BACKEND) uv run python manage.py export_openapi --output ../.openapi.check.json
	diff -q .openapi.check.json docs/openapi.json && rm .openapi.check.json

fmt:
	$(BACKEND) uv run ruff check --fix . && uv run ruff format .

schema-check:  ## schema.sql ↔ Django 마이그레이션 비교 + seed/smoke 실행
	$(BACKEND) uv run bash scripts/schema_check.sh

openapi:       ## docs/openapi.json 갱신
	$(BACKEND) uv run python manage.py export_openapi

migrate:
	$(BACKEND) uv run python manage.py migrate

worker:
	$(BACKEND) uv run python manage.py run_worker

check: lint test schema-check app-check

app-check:     ## RN 앱 타입 검사·ESLint
	cd app && npm run typecheck && npm run lint
