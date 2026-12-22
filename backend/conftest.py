import itertools

import pytest
from django.test import Client

from common.auth import issue_token
from common.models import AppUser, MemberIdentity


@pytest.fixture(autouse=True)
def _fast_job_settings(settings):  # type: ignore[no-untyped-def]
    settings.JOB_BACKOFF_BASE_SECONDS = 0
    settings.JOB_POLL_INTERVAL_SECONDS = 0.01


@pytest.fixture(autouse=True)
def _no_rate_limit(settings):  # type: ignore[no-untyped-def]
    """요청 제한(core/ratelimit.py)은 그 테스트에서만 켠다. 다른 테스트는 같은 IP로 많이 부른다."""
    settings.RATELIMIT_ENABLED = False


# ---------------------------------------------------------------- 구현점 2·3·4 테스트 도구 (impl-2-4·impl-3 conftest)
_seq = itertools.count(1)


@pytest.fixture
def make_user(db):
    def _make(campus="SEOUL", class_group="1", generation=14, status="ACTIVE", gender="MALE", name=None):
        n = next(_seq)
        ident = MemberIdentity.objects.create(
            email=f"user{n}@ssafy.example",
            real_name=name or f"교육생{n}",
            campus=campus,
            class_group=class_group,
            generation=generation,
        )
        return AppUser.objects.create(identity=ident, email=ident.email, gender=gender, birth_year=1998, status=status)

    return _make


class ApiClient:
    def __init__(self, user):
        self.c = Client()
        self.h = {"HTTP_AUTHORIZATION": f"Bearer {issue_token(user.id)}"}

    def get(self, path, **kw):
        return self.c.get(f"/api/v1{path}", **self.h, **kw)

    def post(self, path, data=None):
        return self.c.post(f"/api/v1{path}", data or {}, content_type="application/json", **self.h)

    def patch(self, path, data=None):
        return self.c.patch(f"/api/v1{path}", data or {}, content_type="application/json", **self.h)

    def delete(self, path):
        return self.c.delete(f"/api/v1{path}", **self.h)

    def put(self, path, data=None):
        return self.c.put(f"/api/v1{path}", data or {}, content_type="application/json", **self.h)


@pytest.fixture(autouse=True)
def _jobs_now(settings):
    settings.JOBS_EAGER = "now"


@pytest.fixture
def api():
    return ApiClient
