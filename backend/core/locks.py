"""두 사람 사이의 일을 한 번에 하나씩 처리하는 잠금 (관심·짝사랑·차단이 함께 쓴다)."""

from uuid import UUID

from django.db import connection


def pair_lock(a: UUID, b: UUID) -> None:
    """트랜잭션이 끝날 때까지 이 두 사람을 잠근다. 순서(a, b)는 상관없고, 같은 트랜잭션에서 다시 불러도 된다.

    관심·짝사랑은 이 잠금을 얻은 뒤에 "볼 수 있는 상대인가"를 확인하고, 차단도 같은 잠금을 얻는다.
    그래서 확인과 저장 사이에 차단이 끼어들어 관심이나 매칭이 남는 일이 없다.
    """
    x, y = sorted([str(a), str(b)])
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"pair:{x}:{y}"])
