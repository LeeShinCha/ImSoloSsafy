"""설계 schema.sql로 만든 DB와 Django 마이그레이션으로 만든 DB를 비교한다.

사용: python scripts/schema_parity.py <ref_dsn> <django_dsn>
차이가 있으면 목록을 출력하고 1로 끝난다. Django 전용 테이블(auth_*, django_*, staff_user, otp_*)은
비교하지 않는다.
허용하는 차이: FK 열에 Django가 추가로 만드는 인덱스, varchar unique의 *_like 인덱스, 자동 증가 방식(serial ↔ identity).
"""

import re
import sys
from collections import Counter
from typing import Any

import psycopg

IGNORE = re.compile(r"^(auth_|django_|staff_user|otp_)")


def q(conn: psycopg.Connection[Any], sql: str) -> list[tuple[Any, ...]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        return list(cur.fetchall())


def norm_default(d: str | None) -> str | None:
    if d is None or d.startswith("nextval("):
        return None
    return d.replace("statement_timestamp()", "now()")


def snapshot(dsn: str) -> dict[str, Any]:
    with psycopg.connect(dsn) as conn:
        tables = {
            r[0] for r in q(conn, "SELECT tablename FROM pg_tables WHERE schemaname='public'") if not IGNORE.match(r[0])
        }
        cols: dict[str, list[tuple[Any, ...]]] = {}
        for t, name, udt, length, prec, scale, nullable, default, _identity in q(
            conn,
            """SELECT table_name, column_name, udt_name, character_maximum_length, numeric_precision,
                      numeric_scale, is_nullable, column_default, is_identity
                 FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name, ordinal_position""",
        ):
            if t in tables:
                cols.setdefault(t, []).append(
                    (
                        name,
                        udt,
                        length,
                        prec if udt == "numeric" else None,
                        scale if udt == "numeric" else None,
                        nullable,
                        norm_default(default),
                    )
                )
        cons = q(
            conn,
            """SELECT c.conrelid::regclass::text, c.contype,
                      ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(n, i)
                             JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=k.n ORDER BY k.i),
                      c.confrelid::regclass::text, c.confdeltype, c.condeferrable
                 FROM pg_constraint c JOIN pg_namespace ns ON ns.oid=c.connamespace
                WHERE ns.nspname='public' AND c.contype IN ('p','u','f','c')""",
        )
        pks, uniques, fks, checks = set(), set(), set(), Counter()
        for t, typ, colnames, ref, deltype, deferrable in cons:
            if t not in tables:
                continue
            if typ == "p":
                pks.add((t, tuple(colnames)))
            elif typ == "u":
                uniques.add((t, tuple(colnames), False))
            elif typ == "f":
                fks.add((t, tuple(colnames), ref, deltype, deferrable))
            else:
                checks[t] += 1
        for t, colnames, partial in q(
            conn,
            """SELECT i.indrelid::regclass::text,
                      ARRAY(SELECT a.attname FROM unnest(i.indkey) WITH ORDINALITY k(n, o)
                             JOIN pg_attribute a ON a.attrelid=i.indrelid AND a.attnum=k.n ORDER BY k.o),
                      i.indpred IS NOT NULL
                 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace ns ON ns.oid=c.relnamespace
                WHERE ns.nspname='public' AND i.indisunique AND NOT i.indisprimary""",
        ):
            if t in tables:
                uniques.add((t, tuple(colnames), partial))
        uniques = {(t, c, p) for t, c, p in uniques if not (p is False and (t, c, True) in uniques)}
        indexes = {
            r[0]: r[1]
            for r in q(
                conn,
                "SELECT indexname, regexp_replace(indexdef, '^CREATE (UNIQUE )?INDEX \\S+ ', '') "
                "FROM pg_indexes WHERE schemaname='public'",
            )
        }
        functions = {
            r[0]
            for r in q(
                conn,
                "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public'",
            )
        }
        triggers = {
            (r[0], r[1]) for r in q(conn, "SELECT event_object_table, trigger_name FROM information_schema.triggers")
        }
    return dict(
        tables=tables,
        cols=cols,
        pks=pks,
        uniques=uniques,
        fks=fks,
        checks=checks,
        indexes=indexes,
        functions=functions,
        triggers=triggers,
    )


def compare(ref: dict[str, Any], dj: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for name in sorted(ref["tables"] - dj["tables"]):
        problems.append(f"table missing in Django: {name}")
    for name in sorted(dj["tables"] - ref["tables"]):
        problems.append(f"extra table in Django: {name}")
    for t in sorted(ref["tables"] & dj["tables"]):
        if ref["cols"][t] != dj["cols"][t]:
            for i, (a, b) in enumerate(zip(ref["cols"][t], dj["cols"][t], strict=False)):
                if a != b:
                    problems.append(f"{t} column #{i + 1}: schema.sql {a} != django {b}")
            if len(ref["cols"][t]) != len(dj["cols"][t]):
                problems.append(f"{t}: column count {len(ref['cols'][t])} != {len(dj['cols'][t])}")
        if ref["checks"][t] != dj["checks"][t]:
            problems.append(f"{t}: CHECK count schema.sql {ref['checks'][t]} != django {dj['checks'][t]}")
    for key in ("pks", "uniques", "fks"):
        for item in sorted(ref[key] - dj[key], key=str):
            problems.append(f"{key} missing in Django: {item}")
        for item in sorted(dj[key] - ref[key], key=str):
            problems.append(f"{key} extra in Django: {item}")
    for name, definition in sorted(ref["indexes"].items()):
        if name.endswith("_pkey") or name.endswith("_key"):
            continue
        if dj["indexes"].get(name) != definition:
            problems.append(f"index {name}: schema.sql '{definition}' != django '{dj['indexes'].get(name)}'")
    for name in sorted(ref["functions"] - dj["functions"]):
        problems.append(f"function missing in Django: {name}")
    for item in sorted(ref["triggers"] - dj["triggers"]):
        problems.append(f"trigger missing in Django: {item}")
    return problems


def main() -> int:
    ref, dj = snapshot(sys.argv[1]), snapshot(sys.argv[2])
    problems = compare(ref, dj)
    for p in problems:
        print("DIFF", p)
    print(
        f"schema parity: {len(ref['tables'])} tables in schema.sql, {len(dj['tables'])} in Django, "
        f"{len(problems)} difference(s)"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
