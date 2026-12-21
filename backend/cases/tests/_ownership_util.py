"""U9 실행 소유권 테스트 공용 도우미: '다른 워커'를 진짜 별도 PostgreSQL 연결로 흉내 낸다 (새 테스트 파일에서 import)."""

import psycopg
from django.db import connection

from cases import pipeline


def raw_conn():
    """테스트 연결과 따로 도는 실제 PostgreSQL 연결 (다른 워커 흉내)."""
    s = connection.settings_dict
    return psycopg.connect(dbname=s["NAME"], user=s["USER"], password=s["PASSWORD"], host=s["HOST"], port=s["PORT"], autocommit=False)


def hold_lock(cid, gen, step, unit):
    """다른 연결이 이 일의 실행 잠금을 쥐고 있다 (= 살아 있는 이전 실행). 돌려준 연결을 닫으면 실행이 죽은 것(잠금이 풀린다)."""
    conn = raw_conn()
    cur = conn.cursor()
    cur.execute("SET LOCAL lock_timeout = '3s'")  # 이 테스트 연결이 이미 같은 잠금을 쥐고 있으면(같은 테스트에서 먼저 run 했다) 영원히 기다리지 말고 실패
    cur.execute(pipeline._EXEC_LOCK_SQL.replace("pg_try_advisory_xact_lock", "pg_advisory_xact_lock"), [cid, gen, step, unit])
    return conn


def other_can_lock(cid, gen, step, unit) -> bool:
    conn = raw_conn()
    try:
        cur = conn.cursor()
        cur.execute(pipeline._EXEC_LOCK_SQL, [cid, gen, step, unit])
        return cur.fetchone()[0]
    finally:
        conn.rollback()
        conn.close()
