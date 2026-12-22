"""LLM 테스트 공용 도우미·픽스처 (새 테스트 파일에서 import)."""

import json

import pytest
from django.db import connection

from cases import consent_notice
from cases.llm import gateway as g
from cases.llm.fake import SAMPLES, FakeGateway
from cases.models import CaseStatement, RelationCase

PERSONA = {"persona_code": "REALITY"}
PHONE = "010-9876-5432"
NAME = "김철수 씨"
STORY = "어제 새벽 두 시에 갑자기 문을 걷어찼다는 이야기"


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def add_extraction(case_id):
    q("INSERT INTO case_extraction (case_id, body, prompt_version) VALUES (%s, %s, 'v1')",
      [case_id, json.dumps(SAMPLES[g.INTAKE_EXTRACT], ensure_ascii=False)])


def make_case(user, event="약속에 늦었어요", **kw):
    c = RelationCase.objects.create(author_id=user.id, title="약속 문제", token_budget=kw.pop("token_budget", 12000), **kw)
    CaseStatement.objects.create(case=c, side="A", event=event)
    add_extraction(c.id)
    return c


def runs(case_id):
    return q("SELECT purpose, status, input_tokens, output_tokens FROM llm_run WHERE case_id=%s ORDER BY id", [case_id])


def used(case_id):
    return q("SELECT tokens_used FROM relation_case WHERE id=%s", [case_id])[0][0]


@pytest.fixture
def user(make_user):
    u = make_user()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [u.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    return u


@pytest.fixture
def case(user):
    return make_case(user)


@pytest.fixture
def fake():
    return FakeGateway(capture=True)
