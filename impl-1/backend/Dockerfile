# 하나의 이미지로 web·worker·cron을 모두 돌린다. 실행 명령만 다르다 (ADR-001, ADR-003).
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN DJANGO_DEBUG=true python manage.py collectstatic --noinput -v 0

RUN useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
# Railway가 PORT를 넣어 준다. worker/cron 서비스는 이 명령을 덮어쓴다 (infra/railway/*.toml)
CMD ["sh", "-c", "gunicorn iamsolossafy.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --access-logfile - --access-logformat '%(m)s %(U)s %(s)s %(L)ss'"]
