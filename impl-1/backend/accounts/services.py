"""accounts 쓰기 서비스. 다른 모듈은 이 파일과 selectors.py만 부른다 (ADR-006)."""

import csv
import io
import re
from dataclasses import dataclass, field
from typing import IO
from uuid import UUID

from django.db import IntegrityError, transaction

from accounts.models import RosterEntry
from core.audit import audit

ROSTER_COLUMNS = ("email", "real_name", "campus", "class_group", "generation")
CAMPUS_RE = re.compile(r"^[A-Z_]{2,20}$")  # SEOUL, DAEJEON, GUMI, GWANGJU, BUSAN ...
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_ROSTER_ROWS = 20_000


def normalize_email(email: str) -> str:
    """명단·OTP·탈퇴 해시가 모두 같은 규칙을 쓴다: 앞뒤 공백 제거 + 소문자 (DB email_digest와 같음)."""
    return email.strip().lower()


@dataclass
class RowError:
    line: int  # CSV 파일의 줄 번호 (머리글 = 1)
    reason: str


@dataclass
class ImportResult:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[RowError] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return f"추가 {self.added}, 갱신 {self.updated}, 변경 없음 {self.unchanged}, 오류 {len(self.errors)}"


class RosterImportError(Exception):
    """파일 자체를 읽을 수 없을 때 (머리글 누락, 인코딩 오류 등)."""


def _read_text(file: IO[bytes] | IO[str]) -> str:
    raw = file.read()
    if isinstance(raw, str):
        return raw
    for encoding in ("utf-8-sig", "cp949"):  # 엑셀에서 저장한 CSV는 cp949일 수 있다
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise RosterImportError("CSV 인코딩을 읽을 수 없습니다 (UTF-8 또는 CP949로 저장해 주세요)")


def _parse_row(row: dict[str, str | None]) -> tuple[dict[str, object] | None, str | None]:
    values = {k: (row.get(k) or "").strip() for k in ROSTER_COLUMNS}
    email = normalize_email(values["email"])
    if not EMAIL_RE.match(email) or len(email) > 255:
        return None, "이메일 형식 오류"
    if not values["real_name"] or len(values["real_name"]) > 50:
        return None, "이름이 비었거나 50자를 넘음"
    campus = values["campus"].upper()
    if not CAMPUS_RE.match(campus):
        return None, "캠퍼스 코드 오류 (예: SEOUL)"
    if not values["class_group"] or len(values["class_group"]) > 20:
        return None, "반이 비었거나 20자를 넘음"
    try:
        generation = int(values["generation"])
    except ValueError:
        return None, "기수는 숫자여야 함"
    if not 1 <= generation <= 100:
        return None, "기수 범위 오류"
    return {
        "email": email,
        "real_name": values["real_name"],
        "campus": campus,
        "class_group": values["class_group"],
        "generation": generation,
    }, None


class RosterService:
    @staticmethod
    def import_csv(file: IO[bytes] | IO[str], actor: UUID | None) -> ImportResult:
        """명단 CSV를 넣는다. 같은 이메일은 갱신하고, 잘못된 행은 건너뛰고 줄 번호를 돌려준다.

        머리글: email,real_name,campus,class_group,generation
        """
        reader = csv.DictReader(io.StringIO(_read_text(file)))
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in ROSTER_COLUMNS if c not in header]
        if missing:
            raise RosterImportError(f"머리글에 없는 열: {', '.join(missing)}")
        reader.fieldnames = header

        result = ImportResult()
        seen: dict[str, int] = {}
        for count, row in enumerate(reader, start=1):
            line = reader.line_num  # 빈 줄도 센 실제 줄 번호
            if count > MAX_ROSTER_ROWS:
                result.errors.append(RowError(line, f"{MAX_ROSTER_ROWS}행을 넘어 나머지는 건너뜀"))
                break
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # 빈 줄
            data, error = _parse_row(row)
            if data is None:
                result.errors.append(RowError(line, error or "형식 오류"))
                continue
            email = str(data["email"])
            if email in seen:
                result.errors.append(RowError(line, f"{seen[email]}번째 줄과 이메일 중복"))
                continue
            seen[email] = line
            try:
                with transaction.atomic():
                    entry = RosterEntry.objects.select_for_update().filter(email=email).first()
                    if entry is None:
                        RosterEntry.objects.create(**data)
                        result.added += 1
                    elif any(getattr(entry, k) != v for k, v in data.items()):
                        for k, v in data.items():
                            setattr(entry, k, v)
                        entry.save()
                        result.updated += 1
                    else:
                        result.unchanged += 1
            except IntegrityError:
                result.errors.append(RowError(line, "저장 실패 (동시에 같은 이메일이 들어옴)"))

        audit(actor, "IMPORT_ROSTER", "roster", f"a{result.added}u{result.updated}e{len(result.errors)}")
        return result
