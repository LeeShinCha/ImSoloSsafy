"""설계 SQL 파일(impl-2-4/sql/*.sql)을 마이그레이션에서 그대로 실행한다.

마이그레이션이 파일을 직접 읽으므로 '마이그레이션 RunSQL == sql/*.sql' 이 항상 성립한다(schema-check).
파일을 고치면 새 마이그레이션을 추가해야 하며, 이미 적용된 0001을 고치지 않는다.
"""

from pathlib import Path

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def read_sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8")
