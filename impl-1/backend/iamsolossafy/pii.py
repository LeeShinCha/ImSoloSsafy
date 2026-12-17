"""개인정보 레지스트리 (ADR-010, T-07).

app_user를 가리키는 모든 모델은 여기 등록한다. 탈퇴·파기 테스트가 이 목록으로
'그 user_id 행이 0개'인지 확인하고, 등록이 빠진 모델이 있으면 테스트가 실패한다.

값: (앱 레이블.모델, 사용자 FK 필드들, 탈퇴 시 처리)
  DELETE   : CASCADE로 행 삭제
  ANONYMIZE: SET NULL로 연결을 끊고 트리거가 원문을 지움 (사유 코드 등 PII 아닌 값만 남김)
"""

PII_MODELS: list[tuple[str, tuple[str, ...], str]] = [
    ("accounts.AppUser", ("id",), "DELETE"),
    ("accounts.RefreshToken", ("user",), "DELETE"),
    ("accounts.Consent", ("user",), "DELETE"),
    ("profiles.Profile", ("user",), "DELETE"),
    ("profiles.ProfilePhoto", ("user",), "DELETE"),  # 저장소 파일은 PhotoService.delete_all이 지운다
    ("profiles.ProfileInterest", ("user",), "DELETE"),
    ("assessments.LoveLanguageResult", ("user",), "DELETE"),
    ("assessments.ValueAnswer", ("user",), "DELETE"),
    ("assessments.ValueChangeDay", ("user",), "DELETE"),
    ("assessments.ChoiceAnswer", ("user",), "DELETE"),
    ("profiles.SelfTrait", ("user",), "DELETE"),
    ("preferences.IdealPreference", ("user",), "DELETE"),
    ("preferences.MatchSettings", ("user",), "DELETE"),
    ("preferences.IdealPriority", ("user",), "DELETE"),
    ("preferences.ValueDealbreaker", ("user",), "DELETE"),
    ("matching.MatchCandidate", ("user", "candidate"), "DELETE"),
    ("matching.RecomputeRequest", ("user",), "DELETE"),
    ("matching.Reaction", ("from_user", "to_user"), "DELETE"),
    ("matching.MatchPair", ("user_a", "user_b"), "DELETE"),
    ("matching.MatchContact", ("user",), "DELETE"),
    ("matching.RecommendationExposure", ("viewer", "candidate"), "DELETE"),
    ("crush.CrushSelection", ("from_user",), "DELETE"),  # 나를 지정한 행은 CrushService.purge_targeting
    ("crush.CrushSlotCooldown", ("user",), "DELETE"),
    ("safety.Block", ("blocker", "blocked"), "DELETE"),
    ("safety.Report", ("reporter", "target_user"), "ANONYMIZE"),
    ("safety.Sanction", ("user",), "DELETE"),
    ("safety.Appeal", ("user",), "DELETE"),
    ("ai_content.UserManual", ("user",), "DELETE"),
    ("notifications.DeviceToken", ("user",), "DELETE"),
    ("notifications.Notification", ("user",), "DELETE"),
]

# 이메일 해시로만 연결되는 데이터: otp_code(트리거로 삭제). withdrawn_email은 재가입 제한용으로 의도적으로 남긴다.
# accounts.MemberIdentity(본인 입력 신원 정보)는 app_user가 가리키는 쪽이라 CASCADE가 아니고,
# withdraw()가 함께 지운다 (C-01).
