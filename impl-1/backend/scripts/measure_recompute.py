"""전체 재계산 시간 측정 (T-14 완료 조건). seed_fake_users 다음에 돌린다."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "iamsolossafy.settings")

import django

django.setup()

import time  # noqa: E402

from matching.models import MatchCandidate  # noqa: E402
from matching.services import MatchingService  # noqa: E402

result = MatchingService.recompute_all()
print(
    f"recompute_all: users={int(result['users'])} seconds={result['seconds']:.1f} rows={MatchCandidate.objects.count()}"
)
uid = MatchCandidate.objects.values_list("user_id", flat=True).first()
started = time.perf_counter()
MatchingService.recompute_batch([uid])
print(f"recompute_batch(1 user incl. reverse lists): {time.perf_counter() - started:.2f}s")
