"""notifications 쓰기 서비스: 메일(SES), 인앱 알림 + 푸시(FCM, T-20)."""

import logging
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from core.jobs import enqueue
from notifications.models import DeviceToken, Notification
from notifications.push import InvalidToken, PushMessage, backend

logger = logging.getLogger(__name__)

# 잠금 화면에 보이므로 상대 닉네임·실명을 절대 넣지 않는다 (T-20).
PUSH_TEXT: dict[str, tuple[str, str]] = {
    "MATCHED": ("새 매칭이 있어요", "서로 좋아요를 눌렀어요. 앱에서 확인해 보세요."),
    "CRUSH_MATCHED": ("짝사랑이 이루어졌어요", "서로를 골랐어요. 앱에서 확인해 보세요."),
    "CONTACT_SHARED": ("연락 수단이 도착했어요", "매칭 상대가 연락 수단을 공유했어요. 앱에서 확인해 보세요."),
    "REPORT_READY": ("궁합 리포트가 준비됐어요", "매칭 상대와의 궁합 리포트를 확인해 보세요."),
    "SANCTIONED": ("이용 제한 안내", "이용 제한 내용과 이의 제기 방법을 앱에서 확인해 주세요."),
    "APPEAL_DECIDED": ("이의 제기 결과 안내", "이의 제기 검토가 끝났어요. 앱에서 결과를 확인해 주세요."),
    "SERVICE_ENDING": ("서비스 종료 안내", "수료일에 서비스가 종료되고 모든 정보가 파기됩니다."),
}


class NotificationService:
    @staticmethod
    def email(to: str, template: str, ctx: dict[str, Any]) -> None:
        """템플릿 notifications/templates/email/<template>.txt 의 첫 줄이 제목이다.

        주소는 로그에 남기지 않는다. 실패는 호출한 쪽 흐름을 막지 않고 로그만 남긴다
        (OTP는 다시 요청하면 되므로).
        """
        subject, _, body = render_to_string(f"email/{template}.txt", ctx).partition("\n")
        try:
            send_mail(subject.strip(), body.strip() + "\n", settings.DEFAULT_FROM_EMAIL, [to])
        except Exception:
            logger.exception("email send failed template=%s", template)

    @staticmethod
    def notify(user_id: UUID, kind: str, ref_id: str | None = None, push: bool = True) -> Notification:
        """인앱 알림을 저장하고 푸시는 작업으로 넘긴다 (FCM 장애가 API에 영향 없게). 호출자 트랜잭션과 함께 커밋."""
        if kind not in PUSH_TEXT:
            raise ValueError(kind)
        note = Notification.objects.create(user_id=user_id, kind=kind, ref_id=ref_id)
        if push:
            enqueue("SEND_PUSH", {"notification_id": note.id})
        return note

    @staticmethod
    def push(notification_id: int) -> int:
        """SEND_PUSH 작업 본체. 사용자의 모든 기기로 보낸다. 무효 토큰은 지운다. 보낸 수를 돌려준다.

        FCM 장애(PushUnavailable)는 그대로 던져 작업이 재시도되게 한다.
        """
        note = Notification.objects.filter(id=notification_id).first()
        if note is None:  # 그사이 탈퇴
            return 0
        title, body = PUSH_TEXT[note.kind]
        message = PushMessage(title=title, body=body, data={"kind": note.kind, "ref_id": note.ref_id or ""})
        sent = 0
        for token in DeviceToken.objects.filter(user_id=note.user_id).values_list("token", flat=True):
            try:
                backend().send(token, message)
                sent += 1
            except InvalidToken:
                DeviceToken.objects.filter(user_id=note.user_id, token=token).delete()
        return sent

    @staticmethod
    def register_device(user_id: UUID, token: str) -> None:
        from django.utils import timezone

        # 같은 기기를 다른 계정으로 쓰면 이전 계정의 토큰은 지운다 (남의 알림이 오지 않게)
        DeviceToken.objects.filter(token=token).exclude(user_id=user_id).delete()
        DeviceToken.objects.update_or_create(user_id=user_id, token=token, defaults={"updated_at": timezone.now()})

    @staticmethod
    def unregister_device(user_id: UUID, token: str) -> None:
        DeviceToken.objects.filter(user_id=user_id, token=token).delete()

    @staticmethod
    def mark_read(user_id: UUID, ids: list[int] | None) -> int:
        from django.utils import timezone

        qs = Notification.objects.filter(user_id=user_id, read_at__isnull=True)
        if ids is not None:
            qs = qs.filter(id__in=ids)
        return qs.update(read_at=timezone.now())

    @staticmethod
    def notify_all(user_ids: list[UUID], kind: str) -> int:
        for uid in user_ids:
            NotificationService.notify(uid, kind)
        return len(user_ids)
