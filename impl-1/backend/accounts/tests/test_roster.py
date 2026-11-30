import io
import uuid

import pytest

from accounts.models import RosterEntry
from accounts.services import RosterImportError, RosterService
from core.models import AuditLog

HEADER = "email,real_name,campus,class_group,generation\n"


def csv_file(body: str, encoding: str = "utf-8") -> io.BytesIO:
    return io.BytesIO((HEADER + body).encode(encoding))


@pytest.mark.django_db
def test_import_adds_rows_with_normalized_email() -> None:
    result = RosterService.import_csv(
        csv_file(" Kim.MinJun@SSAFY.example ,김민준,seoul,1,14\nlee@ssafy.example,이서연,DAEJEON,2,14\n"), None
    )
    assert (result.added, result.updated, result.errors) == (2, 0, [])
    entry = RosterEntry.objects.get(email="kim.minjun@ssafy.example")
    assert (entry.campus, entry.class_group, entry.generation) == ("SEOUL", "1", 14)


@pytest.mark.django_db
def test_same_csv_twice_creates_no_duplicates() -> None:
    body = "kim@ssafy.example,김민준,SEOUL,1,14\nlee@ssafy.example,이서연,SEOUL,2,14\n"
    RosterService.import_csv(csv_file(body), None)
    second = RosterService.import_csv(csv_file(body), None)
    assert (second.added, second.updated, second.unchanged) == (0, 0, 2)
    assert RosterEntry.objects.count() == 2


@pytest.mark.django_db
def test_changed_row_is_updated() -> None:
    RosterService.import_csv(csv_file("kim@ssafy.example,김민준,SEOUL,1,14\n"), None)
    result = RosterService.import_csv(csv_file("KIM@ssafy.example,김민준,SEOUL,3,14\n"), None)
    assert result.updated == 1
    assert RosterEntry.objects.get().class_group == "3"


@pytest.mark.django_db
def test_bad_rows_are_skipped_with_line_numbers() -> None:
    body = (
        "ok1@ssafy.example,가나,SEOUL,1,14\n"  # line 2
        "not-an-email,가나,SEOUL,1,14\n"  # line 3
        "ok2@ssafy.example,가나,서울,1,14\n"  # line 4
        "ok3@ssafy.example,가나,SEOUL,1,열네\n"  # line 5
        "\n"
        "ok1@ssafy.example,중복,SEOUL,1,14\n"  # line 7
        "ok4@ssafy.example,가나,GUMI,2,14\n"  # line 8
    )
    result = RosterService.import_csv(csv_file(body), None)
    assert result.added == 2
    assert [e.line for e in result.errors] == [3, 4, 5, 7]
    assert "중복" in result.errors[-1].reason


@pytest.mark.django_db
def test_cp949_csv_from_excel_is_accepted() -> None:
    result = RosterService.import_csv(csv_file("kim@ssafy.example,김민준,SEOUL,1,14\n", "cp949"), None)
    assert result.added == 1
    assert RosterEntry.objects.get().real_name == "김민준"


@pytest.mark.django_db
def test_missing_header_is_rejected() -> None:
    with pytest.raises(RosterImportError):
        RosterService.import_csv(io.BytesIO(b"email,name\nkim@ssafy.example,x\n"), None)


@pytest.mark.django_db
def test_import_is_audited_without_pii() -> None:
    actor = uuid.uuid4()
    RosterService.import_csv(csv_file("kim@ssafy.example,김민준,SEOUL,1,14\n"), actor)
    log = AuditLog.objects.get(action="IMPORT_ROSTER")
    assert log.actor_id == actor
    assert "kim" not in log.target_id and "김" not in log.target_id
