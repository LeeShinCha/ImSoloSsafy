"""R-02 보안 점검: 로그인 없이 부를 수 있는 API는 정해 둔 목록뿐이다 (구현점 1~4 전체 경로를 실제로 불러 본다)."""

import json
import re
from pathlib import Path

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db

OPENAPI = json.loads((Path(__file__).resolve().parents[3] / "docs" / "openapi.json").read_text(encoding="utf-8"))

# 로그인 없이 열려 있어야 하는 경로 (그 밖의 경로가 열려 있으면 이 테스트가 실패한다)
PUBLIC = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/service-status"),
    ("GET", "/api/v1/auth/profile-options"),
    ("GET", "/api/v1/assessments/love-language/questions"),  # 가입 전 공개된 질문과 보기만
    ("POST", "/api/v1/auth/otp"),
    ("POST", "/api/v1/auth/verify"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/photos/{token}"),  # 서명 주소: 열 때마다 서명·만료·권한을 확인한다
    ("GET", "/api/v1/assessments/love-language/questions"),  # 비회원 연애 테스트의 공용 문항만 제공한다
}


def operations() -> list[tuple[str, str]]:
    return [(m.upper(), p) for p, ops in OPENAPI["paths"].items() for m in ops]


def concrete(path: str) -> str:
    def fill(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in {"user_id", "target_id"}:
            return "00000000-0000-4000-8000-000000000001"
        if name in {"kind"}:
            return "PHOTO_PROCESSING"
        if name in {"action"}:
            return "accept"
        if name == "token":
            return "x"
        return "1"

    return re.sub(r"\{(?:int:)?(\w+)\}", fill, path)


@pytest.mark.parametrize(("method", "path"), [op for op in operations() if op not in PUBLIC])
def test_every_other_route_needs_login(method: str, path: str) -> None:
    response = Client().generic(method, concrete(path), data="{}", content_type="application/json")
    assert response.status_code == 401, f"{method} {path} → {response.status_code}"


def test_public_list_is_still_in_the_api() -> None:
    assert PUBLIC <= set(operations())  # 목록이 오래되면 알 수 있게


def test_guest_questions_and_options_contain_no_member_data() -> None:
    client = Client()
    questions = client.get("/api/v1/assessments/love-language/questions").json()
    for question in questions:
        assert set(question) == {"id", "code", "version", "body", "options", "category", "category_label"}
        for option in question["options"]:
            assert set(option) == {"index", "label"}
    limits = client.get("/api/v1/auth/profile-options").json()
    assert set(limits) == {"generations", "min_birth_year", "max_birth_year", "classes"}


def test_bad_token_is_rejected() -> None:
    response = Client().get("/api/v1/me/profile", HTTP_AUTHORIZATION="Bearer not-a-jwt")
    assert response.status_code == 401


def test_demo_login_route_is_not_in_the_app() -> None:
    """비밀번호 없는 체험 로그인(/demo/session)은 scripts/demo.py에만 있고 서버 URL에는 없다."""
    assert Client().post("/demo/session?who=0").status_code == 404
    assert Client().get("/demo/members").status_code == 404
