"""설계 SQL 파일(저장소 맨 위 sql/*.sql)을 마이그레이션에서 그대로 실행한다.

마이그레이션이 파일을 직접 읽으므로 '마이그레이션 RunSQL == sql/*.sql' 이 항상 성립한다(schema-check).
파일을 고치면 새 마이그레이션을 추가해야 하며, 이미 적용된 0001을 고치지 않는다.
"""

from pathlib import Path

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def read_sql(name: str) -> str:
    return (SQL_DIR / name).read_text(encoding="utf-8")


def drop_sql(name: str, part: str | None = None) -> str:
    """설계 SQL 파일이 만든 테이블·함수를 지우는 역방향 SQL (마이그레이션 되돌리기용).

    구현점 1의 마이그레이션을 되돌릴 때(예: 테스트의 migrate accounts 0002) 이 앱들도 같이 되돌려지므로,
    되돌린 뒤 다시 적용할 수 있게 자기가 만든 것만 지운다. 공통 테이블은 건드리지 않는다.
    """
    import re

    text = part if part is not None else read_sql(name)
    tables = re.findall(r"CREATE TABLE (\w+)", text)
    funcs = re.findall(r"CREATE (?:OR REPLACE )?FUNCTION (\w+)", text)
    out = [f"DROP TABLE IF EXISTS {t} CASCADE;" for t in reversed(tables)]
    out += [f"DROP FUNCTION IF EXISTS {f} CASCADE;" for f in dict.fromkeys(funcs)]
    return "\n".join(out)
