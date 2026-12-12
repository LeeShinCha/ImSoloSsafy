from typing import Any

from core.jobs import handler
from profiles.photos import delete_objects


@handler("DELETE_PHOTOS")
def delete_photos(payload: dict[str, Any]) -> None:
    """저장소 파일 삭제. 실패하면 작업 큐가 다시 시도한다."""
    delete_objects(payload["keys"])
