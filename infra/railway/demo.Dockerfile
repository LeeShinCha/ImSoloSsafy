# 체험판 전용 이미지 (운영 이미지는 backend/Dockerfile). 저장소 맨 위에서 빌드한다: 마이그레이션이 sql/ 을 읽고,
# 체험 화면(web/dist, app/demo/dist)과 가상 회원(dummy-data)이 같이 있어야 해서다.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PATH="/srv/backend/.venv/bin:$PATH" DEMO_HOSTED=1
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /srv/backend

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ /srv/backend/
COPY sql/ /srv/sql/
COPY web/dist/ /srv/web/dist/
COPY app/demo/dist/ /srv/app/demo/dist/
COPY dummy-data/ /srv/dummy-data/
RUN useradd --create-home app

# 볼륨은 root 소유로 붙는다. 주인만 바꾸고 바로 일반 사용자로 내려가서 실행한다
CMD ["sh", "-c", "chown app:app \"${RAILWAY_VOLUME_MOUNT_PATH:?볼륨을 연결해 주세요}\" && exec setpriv --reuid=app --regid=app --init-groups --no-new-privs python scripts/demo.py"]
