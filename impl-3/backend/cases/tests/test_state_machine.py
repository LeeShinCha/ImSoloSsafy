"""T3-03: Python 전이 표 == DB case_transition_allowed(), 전이 서비스 동작."""

import itertools

import pytest
from django.db import connection

from cases.models import RelationCase
from cases.state_machine import STATES, CaseStateMachine
from common.errors import ApiError

pytestmark = pytest.mark.django_db


def test_states_are_eight():
    assert len(STATES) == 8


@pytest.mark.parametrize("a,b", list(itertools.product(STATES, STATES)))
def test_table_matches_db(a, b):
    with connection.cursor() as cur:
        cur.execute("SELECT case_transition_allowed(%s, %s)", [a, b])
        assert cur.fetchone()[0] == CaseStateMachine.can(a, b), (a, b)


def test_unknown_state_not_allowed():
    assert not CaseStateMachine.can("NOPE", "READY")
    assert not CaseStateMachine.can("RECEIVED", "NOPE")


@pytest.fixture
def case(make_user):
    u = make_user()
    with connection.cursor() as cur:
        cur.execute("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', 'draft-1')", [u.id])
    return RelationCase.objects.create(author_id=u.id, title="사연", input_ver=1, safety_ver=1)


def test_transition_ok(case):
    assert CaseStateMachine.transition(case.id, "QUESTIONING").status == "QUESTIONING"
    assert RelationCase.objects.get(id=case.id).status == "QUESTIONING"


def test_transition_invalid_raises_409(case):
    with pytest.raises(ApiError) as e:
        CaseStateMachine.transition(case.id, "COMPLETED")
    assert e.value.code == "CASE_BAD_TRANSITION" and e.value.status == 409


def test_safety_redirect_is_terminal(case):
    CaseStateMachine.transition(case.id, "SAFETY_REDIRECT")
    with pytest.raises(ApiError):
        CaseStateMachine.transition(case.id, "READY")


def test_missing_case_404():
    with pytest.raises(ApiError) as e:
        CaseStateMachine.transition(999999999, "READY")
    assert e.value.status == 404
