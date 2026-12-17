"""알림 (임시 공통). notification 테이블에 넣고 FCM 발송 job 을 등록한다.

본문에 이름·메시지·글 내용을 넣지 않는다(잠금화면 노출 방지). kind 와 참조만 남긴다.
"""

from django.db import connection

from common import jobs


def notify(user_id, kind: str, ref_type: str | None = None, ref_id=None) -> None:
    with connection.cursor() as cur:
        cur.execute(
            "INSERT INTO notification (user_id, kind, ref_type, ref_id) VALUES (%s, %s, %s, %s) RETURNING id",
            [str(user_id), kind, ref_type, None if ref_id is None else str(ref_id)],
        )
        nid = cur.fetchone()[0]
    jobs.enqueue("SEND_PUSH", {"notification_id": nid})
