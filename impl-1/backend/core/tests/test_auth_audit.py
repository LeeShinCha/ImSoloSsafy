import uuid

import jwt
import pytest
from django.conf import settings
from django.http import HttpRequest

from core.audit import audit
from core.auth import JWTAuth, decode_access_token, issue_access_token
from core.models import AuditLog


def test_access_token_round_trip() -> None:
    user_id = uuid.uuid4()
    assert decode_access_token(issue_access_token(user_id)) == user_id


def test_expired_or_wrong_type_token_is_rejected() -> None:
    expired = jwt.encode({"sub": str(uuid.uuid4()), "typ": "access", "exp": 1}, settings.JWT_SIGNING_KEY, "HS256")
    refresh_like = jwt.encode({"sub": str(uuid.uuid4()), "typ": "refresh"}, settings.JWT_SIGNING_KEY, "HS256")
    assert decode_access_token(expired) is None
    assert decode_access_token(refresh_like) is None
    assert decode_access_token("garbage") is None


def test_bearer_auth_sets_user_id() -> None:
    user_id = uuid.uuid4()
    assert JWTAuth().authenticate(HttpRequest(), issue_access_token(user_id)) == user_id


@pytest.mark.django_db
def test_audit_records_action_without_pii() -> None:
    actor = uuid.uuid4()
    audit(actor, "IMPORT_ROSTER", "roster_upload", 42)
    row = AuditLog.objects.get()
    assert (row.actor_id, row.action, row.target_type, row.target_id) == (actor, "IMPORT_ROSTER", "roster_upload", "42")
