from datetime import datetime

from django.conf import settings
from django.http import HttpRequest
from ninja import Router, Schema

from lifecycle.services import Phase, banner, phase

router = Router(tags=["lifecycle"])


class ServiceStatusOut(Schema):
    phase: str
    end_at: datetime
    banner: str | None
    write_locked: bool


@router.get("/service-status", response=ServiceStatusOut, auth=None, summary="서비스 종료 단계 (앱 배너용)")
def service_status(request: HttpRequest) -> dict[str, object]:
    p = phase()
    return {
        "phase": p.value,
        "end_at": settings.SERVICE_END_AT,
        "banner": banner(p),
        "write_locked": p != Phase.NORMAL and p != Phase.NOTICE,
    }
