"""notifications 쓰기 서비스: 메일(SES), 푸시(FCM, T-20)."""

import logging
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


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
