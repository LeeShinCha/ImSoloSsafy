# 매칭 점수 규칙 (T-10~T-14, ADR-007)

코드: `backend/matching/engine.py` (Django 없는 순수 함수). 손으로 계산한 사례 22개: `backend/matching/tests/golden/pairs.json`.
여기 적힌 값 중 "제안"은 구현하면서 정한 것이라 팀이 바꿀 수 있다. 바꾸면 골든 사례도 같이 고친다.

## 입력

| 요소 | 원자료 | 모양 |
|---|---|---|
| 사랑의 언어 | 2지선다 10문항 (5축의 모든 짝을 한 번씩 비교) | 5축 점수 (words, quality_time, gifts, service, touch), 각 0~4 |
| 가치관 | "괜찮다 / 안 괜찮다" 20문항, 일부만 답해도 됨 | {문항 id: true/false} |
| 관심사 | 프로필, 최대 10개 | id 집합 |
| 이상형 조건 | 본인만 보는 조건 + 절대 조건 여부 | AGE_RANGE, GENDER, CAMPUS, LOVE_LANGUAGE, INTEREST, VALUE_QUESTION |
| 나이 | 가입 시 출생연도 | 정수 |
| TOP5 | 5개 요소의 순위 | 가중치 5·4·3·2·1 ÷ 15. 안 정하면 각 0.2 |

## 유형

- 사랑의 언어 대표 유형(T1-06, 설계 v3): 점수가 가장 큰 축. **동률이면 공동 대표 유형으로 모두 보여 주되 최대 2개**, 셋 이상 같으면 words → quality_time → gifts → service → touch 순서로 앞선 2개. 첫 번째가 주 유형(유형 키 `LL:`·카드 표시)이다.
- 사랑의 언어 관점(T1-06): 받고 싶은 방식(RECEIVE, 필수)과 표현하는 방식(GIVE, 선택)을 따로 저장한다. GIVE는 RECEIVE를 한 뒤에만 낼 수 있다. 점수 엔진 입력 `love`는 RECEIVE, `love_give`는 GIVE (엔진에서 GIVE를 쓰는 것은 T1-08).
- 가치관 성향(제안): 답한 문항이 5개 이상일 때 '괜찮다' 비율 ≥ 2/3 → FREE(자유로운 편), ≤ 1/3 → PLANNER(신중한 편), 그 사이 BALANCED. AI 사용설명서의 유형 키 `LL:<사랑의 언어>|V:<가치관 성향>`(15가지)에 쓴다.
- 문항 버전(T1-05, 설계 v3): 응답은 `question.id`(문항 버전)에 묶인다. 문항이 바뀌면 같은 `code`로 새 `version`을 만들고 이전 버전을 끈다. 점수·유형은 **활성 버전 응답만** 쓰므로 버전이 다른 응답끼리는 비교하지 않는다.

## 점수

```
sim_VALUES           = 공통 문항 중 같은 답 비율 (공통 3문항 미만이면 자료 없음)
sim_LOVE_LANGUAGE    = Σ min(a_i, b_i) / Σ max(a_i, b_i)
sim_INTERESTS        = |A∩B| / |A∪B|
sim_IDEAL_CONDITIONS = a의 조건 중 b가 맞는 비율 (조건이 없으면 1, b 쪽 자료가 없는 조건은 불일치)
sim_AGE              = max(0, 1 − |출생연도 차| / 10)
한쪽에 자료가 없는 요소는 0.5 (중립, 제안)

s(a→b) = Σ w_a[f] · sim_f(a, b)
S(a,b) = 2·s(a→b)·s(b→a) / (s(a→b) + s(b→a))   한쪽이 0이면 0
```

- 절대 조건은 점수 전에 **양쪽 모두** 확인한다. 하나라도 안 맞으면 서로의 목록에 없다.
- 상위 K=100만 `match_candidate`에 저장. 동점은 상대 id 오름차순. 점수 0은 저장하지 않는다.
- 카드의 "가치관 일치율"은 `sim_VALUES` (공통 문항 3개 미만이면 표시 안 함).
- GENDER 조건은 설계에 없던 항목이라 추가했다 (제안). 정하지 않으면 성별로 거르지 않는다.

## 재계산

- 프로필·테스트·이상형을 바꾸면 `recompute_request`에 한 행(같은 사람은 합쳐짐). cron이 5분마다 `RECOMPUTE` 작업을 넣고 워커가 쌓인 요청을 한 번에 처리 → 10분 안에 반영.
- 요청한 사람의 목록을 통째로 바꾸고, 그 사람을 볼 수 있는 상대들의 목록에서도 그 사람 점수를 고친 뒤 상위 K만 남긴다.
- 매일 밤 `RECOMPUTE_ALL`이 전체 목록을 새로 만든다.
- 노출 규칙(차단·정지·같은 반·추천 캠퍼스)은 `safety.selectors.VisibilitySnapshot`이 `visible_to()`와 같은 규칙으로 메모리에서 판단한다. 피드를 읽을 때 `visible_to()`로 한 번 더 거른다.

## 측정 (로컬, 컨테이너 1코어)

| 항목 | 값 |
|---|---|
| 후보 5,000명 대상 1명 계산 (엔진만) | 0.10초 (테스트 기준 1초) |
| 5,000명 전체 재계산 (밤 작업, 동시에 다른 테스트가 돌던 상태) | 378.6초 (약 6분 19초), match_candidate 500,000행 |
| 1명 요청 재계산 (상대 쪽 목록 갱신 포함) | 0.82초 |

측정: `ALLOW_FAKE_USERS=1 python scripts/seed_fake_users.py 5000` 후 `python scripts/measure_recompute.py` (2026-11-30, 클라우드 컨테이너).
전체 재계산은 순수 Python으로 2,500만 쌍을 계산한다. 밤 cron(04:00 KST)에서 돌므로 지금은 충분하지만, 인원이 늘면
numpy 벡터화나 캠퍼스별 분할 작업으로 줄일 수 있다. staging(Railway) 실측은 P-03에서 다시 기록한다.
