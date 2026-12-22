발표용 더미 사용자 20명 (남 10, 여 10). 모두 가상 인물이며 실존 인물과 무관합니다.
캠퍼스: 서울·대전·구미·부울경·광주 각 4명 (남 2, 여 2). 기수: 14기·15기.

[폴더 구성]
각 폴더: 정보.txt (JSON) + 이름_캠퍼스_기수_프로필프롬프트.txt (이미지 생성용) + 프로필 이미지(jpg, AI 생성).
정보.txt 의 profile_image / photos 가 실제로 쓰는 파일입니다. 원본 PNG 는 용량(약 480MB) 때문에 git 에 올리지 않습니다.
DB 에 넣기: backend 에서 `ALLOW_FAKE_USERS=1 uv run python scripts/seed_dummy_users.py` (체험 화면용은 `--demo`).

[정보.txt 필드]
- 기본: name, gender, campus, campus_code, generation, generation_num, birth_year, height_cm, mbti, bio
- 앱 프로필 그대로 쓰는 값: date_styles, hashtags, traits (앱의 성향 요인 코드와 같은 값: SMOKING·DRINKING·LIFE_PATTERN·
  CONTACT_FREQ·DATE_FREQ·PERSONAL_TIME·RELIGION·TATTOO·PIERCING·CLUB·OPPOSITE_FRIEND·EX_CONTACT·ONE_ON_ONE),
  interests (관심사 이름), profile_image, photos (첫 장이 대표 사진)
- 사람이 읽는 값: traits_label (traits 의 한글 표시), major (전공/비전공), track (반), hometown,
  love_language (사랑의 언어), personality (성격), weekend (주말 루틴), speech (말투), ideal_type (이상형),
  dealbreaker (절대 안 되는 것), ssafy_role / project (SSAFY 역할·프로젝트), demo_note (발표에서 쓰기 좋은 장면)
- dummy: true (더미 표시)

[발표 시연 추천 조합]
- 커플 연결 + 시시비비 (데이트 빈도 갈등): 박서진 ↔ 이수아 (부울경)
- 시시비비 (약속 변경 갈등): 정우성 ↔ 정예린
- 시시비비 사연 작성자(A) 예시: 김하은 (서운함을 쌓아 두는 성격)
- 캐릭터 판정에 반박하는 사용자: 최유나
- 궁합 리포트 차이 (가치관): 이준호 (이성과 단둘이 만남 = 안 괜찮음) ↔ 최유나 (괜찮음, 전 연인과 연락함)
- 생활 패턴 차이: 오세훈 (아침형·술 안 마심) ↔ 임재욱 (저녁형)
- 공통 관심사 추천: 임재욱 ↔ 박채원 (재즈)
- 주의: 정우성·한소희는 실존 배우와 이름이 같습니다.

[20명 요약]
- 강동석 (남, 부울경 14기, 1998년생, ISTP, 임베디드 반) — 임베디드 / 사랑의 언어: 봉사(행동)
- 김도윤 (남, 서울 15기, 2000년생, ENFP, Python 반) — 프론트엔드 · UI 담당 / 사랑의 언어: 함께하는 시간
- 박서진 (남, 부울경 15기, 2001년생, ESFJ, Python 반) — 풀스택 · 발표 담당 / 사랑의 언어: 스킨십
- 오세훈 (남, 대전 15기, 2001년생, ENTJ, Java 반) — 팀장 · PM / 사랑의 언어: 봉사(행동)
- 윤상철 (남, 구미 15기, 1997년생, INFJ, 임베디드 반) — 임베디드 · 하드웨어 연동 / 사랑의 언어: 인정하는 말
- 이준호 (남, 대전 14기, 1999년생, ISTJ, Java 반) — 백엔드 · 팀장 / 사랑의 언어: 인정하는 말
- 임재욱 (남, 광주 14기, 1999년생, INTJ, Java 반) — 알고리즘 · 백엔드 / 사랑의 언어: 함께하는 시간
- 정우성 (남, 광주 15기, 2000년생, ESTP, Python 반) — 프론트엔드 / 사랑의 언어: 스킨십
- 최민재 (남, 구미 14기, 1998년생, INTP, Java 반) — 백엔드 · DB 설계 / 사랑의 언어: 함께하는 시간
- 한지훈 (남, 서울 14기, 1999년생, ISFP, Python 반) — 기획 · 디자인 / 사랑의 언어: 선물
- 강미경 (여, 구미 14기, 1998년생, INTJ, Java 반) — 백엔드 · 데이터 / 사랑의 언어: 봉사(행동)
- 김하은 (여, 대전 14기, 2000년생, ISFJ, Python 반) — QA · 문서화 / 사랑의 언어: 봉사(행동)
- 박채원 (여, 광주 14기, 1999년생, INFP, Python 반) — UI/UX 디자인 / 사랑의 언어: 선물
- 서지민 (여, 서울 15기, 2001년생, ENFJ, Python 반) — 프론트엔드 · 발표 / 사랑의 언어: 인정하는 말
- 오정숙 (여, 부울경 14기, 1999년생, ESFJ, Python 반) — QA · 팀 분위기 담당 / 사랑의 언어: 봉사(행동)
- 윤다솜 (여, 광주 15기, 2000년생, ISFP, Python 반) — 프론트엔드 / 사랑의 언어: 선물
- 이수아 (여, 부울경 15기, 2001년생, ESFP, Python 반) — 프론트엔드 / 사랑의 언어: 함께하는 시간
- 정예린 (여, 구미 15기, 2000년생, ESTJ, Java 반) — 백엔드 · 일정 관리 / 사랑의 언어: 인정하는 말
- 최유나 (여, 서울 14기, 1999년생, ENTP, Python 반) — 기획 · 백엔드 / 사랑의 언어: 함께하는 시간
- 한소희 (여, 대전 15기, 2001년생, ISTP, Java 반) — 백엔드 · 인프라 / 사랑의 언어: 함께하는 시간
