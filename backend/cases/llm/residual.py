"""잔존 식별자 탐지기 — mask_pii 와 독립된 두 번째 검사 (구현을 공유하지 않는다).

마스킹이 끝난 문자열에 '아직도' 강한 식별 신호가 남았는지만 본다. 걸리면 전송을 막는다 (LLMBlocked PII_REMAINING).
보수적으로, 일상 문장을 막는 오탐을 줄이는 쪽으로 만들었다 (날짜 '2024-12-11', '3년', '카톡 ok' 는 통과).

신호
  DIGITS    자리표시자 '[...]' 밖의 숫자 7자리 이상 연속, 또는 3-4-4 꼴로 구분된 번호
  AT        '@'
  URL       http / www. / .com .kr .net .co 등 도메인 꼴
  SNS_ID    카톡·인스타 등 + 영문·숫자 아이디 (숫자·_·. 가 있거나 6자 이상)
  NAME      (전송 경계는 막지 않고 [이름] 으로 바꾼다 — mask_names) 낱말 앞이 한글이 아닌 위치에서 두 규칙:
            1) 흔한 성(姓, 두 글자 성 포함) + 흔한 이름 사전(given_names.py): 뒤에 조사가 무엇이든, 조사가 없어도 가린다.
            2) 흔한 성 + 아무 한글 2자 + 사람 조사(가·는·한테·랑·에게…): 사전에 없는 이름용.
            2)에서 '에/게/로/도/은/는/의' 로 끝나는 3음절은 조사가 '는' 일 때 제외한다(이번에는, 최근에는 …). '서' 는 '에서·해서' 꼴만 제외한다.
            한계: 성 없이 쓴 이름(민준이가), 사전에도 없고 사람 조사도 안 붙은 이름(…은·의·를), 성과 이름을 띄어 쓴 것, 외자·세 글자 이름,
            영문 이름은 못 가린다. 일반 낱말과 겹쳐 뺀 말(_NOT_NAMES·_BARE_NOUNS)과 같은 이름도 일부 경우에 남는다.
            용언 활용형(하는지는·정하자는·안된다는 …)은 둘째·끝 글자를 함께 보고 '는' 에만 푼다 (_NEVER_NAME_SECOND, _GUARDED_INFLECTIONS).
            '~하는' 은 용언 목록(verb_stems.py)에 있을 때만 푼다. 모르는 낱말은 이름으로 본다 (김슬하는·박다하는).
"""

from __future__ import annotations

import re

from cases.llm.given_names import GIVEN_NAMES
from cases.llm.verb_stems import HADA_VERBS

_PLACEHOLDER = re.compile(r"\[[^\]\n]{1,12}\]")
_DIGITS = re.compile(r"\d{7,}|(?<!\d)\d{2,4}[\s.-]\d{3,4}[\s.-]\d{4}(?!\d)")
_SPLIT = re.compile(r"(?<!\d)\d+(?:[^\w]{1,3}\d+)+(?!\d)")  # 기호·공백·이모지(최대 3자)로만 이어진 숫자 묶음
_URL = re.compile(r"https?|www(?![A-Za-z])|\.(?:com|kr|net|org|io|me|co)\b", re.I)
_SNS = re.compile(
    r"(?:kakao|insta|카톡|카카오|인스타|라인|텔레그램|디스코드|트위터|페북)\w{0,6}\s*(?:(?:아이디|id|계정)\s*)?(?:[:=는은]\s*)?([A-Za-z0-9._]{4,})",
    re.I,
)
_SURNAMES = (
    "김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구민나진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예경봉사부"
)
_NAME = re.compile(
    rf"(?<![가-힣])(?P<word>[{_SURNAMES}][가-힣](?P<y>[가-힣]))(?:이가|이는|이한테|이랑|이에게|가|는|한테|랑|에게)(?![가-힣])"
)
_NOT_NAME_END = set("에게서로도은는의")
# '~서' 로 끝나는 말은 둘째 글자가 이 음절(안에서·좋아해서·하면서·여기서 …)일 때만 일반 말이다. 이름(민서·윤서·준서·현서 …)의 앞 글자는 넣지 않는다.
_SEO_SECOND = set("에면해라래어아여와워져려봐돼줘써커러쳐켜셔며기디나가제뤄뻐빠겨혀펴꿔퍼떠로서")
# 위 규칙으로 안 걸리는 '~서' 문서·장소 낱말
_SEO_WORDS = frozenset(
    "지원서 신청서 이력서 고지서 안내서 설명서 진술서 소개서 진단서 기획서 반성서 성명서 송장서 주문서 연설서 지시서 경위서 사유서 설문서 "
    "공문서 명세서 제안서 제출서 선언서 진정서 지침서 전문서 인문서 소견서 양식서 추천서 성적서 전부서 이순서 현장서 부산서 인천서".split()
)
# '~가/한테/랑' 이 붙어도 일반 말인 '에·게·로·도' 끝 낱말 (이대로가, 어떻게랑 …)
_END_WORDS = frozenset("이대로 제대로 정반대 이정도 어느정도 어떻게 이렇게 이번에 마음에 주제로 성격도 연락도 문자도".split())
# 성 글자로 시작하는 흔한 3음절 낱말 (+ 조사). 이름으로 오탐하지 않는다. 이름 탐지는 어차피 불완전하다 — 이 목록은 자주 쓰는 말만 덮는다.
COMMON_WORDS = frozenset(
    "연락처 이야기 나머지 어머니 전화기 선생님 사장님 부모님 어머님 아버님 할머님 교수님 고객님 간호사 소개팅 주인공 "
    "연락 문자 정말 조금 진짜 이번 장소 시간 주소지 사진기 노래방 전화번호 문제점 마지막 우리집 한국어 영어 "
    "여자친구 남자친구 신경질 오해가 기분이 고민이 민감해 반응이 성격이 표정이 말투가 인정이 지금이 오늘이 어제가".split()
)


# '~하는/~히는/~해는' 꼴 용언·부사: 성 글자로 시작하는 2음절 낱말 + 하/히/해 (사랑하는·전화하는·정확히는 …) 는 이름꼴(성+이름 2자+조사)로 오탐되던 대표 패턴.
# 낱말 자체를 적는다 (앞 두 글자 접두 일치가 아니라 '낱말 + 하/히/해' 일치). 실제 이름과 겹치기 쉬운 낱말(고민·유지·이유 같은 이름 글자 조합)은 일부러 뺀다 — 이름 마스킹을 약화하지 않는다.
_HADA_STEMS = frozenset(
    "전화 반복 강요 방해 사과 인정 주장 위협 표현 선택 사랑 제안 오해 신뢰 기대 노력 고백 연락 신경 정확 조용 서서 소홀 신중 은근 강조 "
    "조심 주의 정리 고려 인식 연습 신고 설명 설득 소통 소개 전달 정직 조정 조절 조언 존중 지시 지적 집착 차별 참견 참고 추궁 추천 추측 "
    "통제 통화 판단 포기 폭로 한탄 합의 해명 해결 허락 허용 협박 협의 호소 화해 확인 환영 후회 흥분 간섭 감사 강제 거절 거부 걱정 결정 경고 경계 "
    "공유 관찰 구속 금지 기억 대화 대답 도발 동의 동정 만족 무시 문의 반박 반응 방치 배려 배신 변명 보고 복수 부탁 분노 비교 비난 사용 상담 "
    "선호 설정 소리 속상 수용 심각 안심 암시 약속 양보 억울 연애 예상 외면 용서 우려 위로 의존 의심 이별 입장 자랑 자책 작성 재촉 저장 적응 "
    "전환 전송 제외 제한 제공 제시 조사 주목 중단 증명 진행 진심 질투 차단 참여 책임 처리 청구 체크 초대 취소 치료 포함 표시 해석 행동 "
    "협조 호응 확신 활용 회피 훼손 이해 공감 지속 지각".split()
)
_HADA_ENDS = set("하히해")
# ---- 사전 이름 규칙 (성 + GIVEN_NAMES) ----
_COMPOUND_SURNAMES = "남궁|황보|제갈|선우|독고|사공|서문"
_JOSA = (
    "에게선|한테선|에게서|한테서|에서|한텐|였던|였어|였는데|였고|였지만|였지|이었던|이었는데|이었어|인지|라니|라면|이라면|더러|보고|"
    "이라고|이라는|이라서|이었다|이에요|께서|부터|까지|보다|처럼|하고|한테|에게|마저|조차|밖에|이나|이랑|이야|라고|라는|라서|"
    "였다|이다|예요|인데요|인데|네요|이네요|이었어요|였어요|이라며|라며|이라던|라던|이던데|던데|이고|이며|이란|만큼|따라|같이|끼리|대로|으로|이|은|는|가|와|과|를|을|도|의|만|야|아|랑|께|나|란|뿐|로|에|씨|님|군|양|네"
)
# 이름에 붙여 쓰는 말 (가릴 때 그대로 남긴다)
_SUFFIX = (
    "입니다|이죠|죠|임|잖아요|잖아|거든요|거든|였습니다|이었습니다|라던데|때문에|때문|땜에|쪽|꺼|네집|랑은|"
    "오빠|언니|누나|형|동생|선배|후배|쌤|선생님|팀장|대리|과장|부장|사원"
)
_DICT = re.compile(
    rf"(?<![가-힣])(?P<word>(?:{_COMPOUND_SURNAMES}|[{_SURNAMES}라])(?P<given>{"|".join(sorted(GIVEN_NAMES))}))(?P<josa>(?:{_SUFFIX}|{_JOSA}){{0,4}})(?![가-힣])"
)
# 가려도 조사를 남기지 않고 함께 지우는 꼴 (_NAME 과 같은 모양)
_EATEN_JOSA = frozenset("이가 이는 이한테 이랑 이에게 가 는 한테 랑 에게".split())
# '성 + 사전 이름' 이 흔한 말인 것: 사전 규칙에서는 늘 건드리지 않는다 (사람 조사가 붙으면 2)번 규칙이 전처럼 본다)
# 낱말 전체가 흔한 말이라 사전 규칙에서 빼는 것 (가·는·한테 등이 붙으면 2)번 규칙이 전처럼 본다)
_NOT_NAMES = frozenset(
    "이나라 하소연 이태리 기준서 표준서 공연서 사진서 구성원 국정원 고시원 국민주 인민주 서민주 반민주 안정화 인정화 공정화 진정인 함정원 "
    "표현주 소유주 현재성 현재인 부재인 사태인 우승기 나아진 모아진 모여진 인하율 여주연 남주연 여성미 남성미 구성미 지정석 고정석 "
    "백수인 한정식 고정식 방지용 유지용 금지용 소지용 지지용 표지용 편지용 공지용 반지용".split()
)
# 조사 없이 끝나면 일반 말로 보는 것 ('씨·님' 이 뒤따르거나 조사가 붙으면 이름). '~은' 은 명사 + 은, '~한' 은 용언, '~하나' 는 '편하나(만)' 꼴
_BARE_NOUNS = frozenset(
    "여성은 남성은 이성은 인성은 지성은 구성은 본성은 조성은 반성은 양성은 모성은 천성은 기성은 편성은 명성은 신성은 정성은 "
    "인정은 안정은 진정은 고정은 국정은 조정은 추정은 심정은 설정은 표정은 사정은 부정은 긍정은 여정은 선정은 지정은 공정은 예정은 "
    "우정은 모정은 함정은 보정은 배정은 방정은 원정은 주정은 정정은 한정은 "
    "반영은 공영은 국영은 방영은 안경은 변경은 배경은 신경은 구경은 전경은 서정은 우승은 연승은 전승은 반승은 "
    "마주한 편하나 원하나 변하나 선하나 전하나 구하나 심하나".split()
)
# '낱말 + 나' · '낱말 + 라' 꼴(여유나 · 정보라는): 조사가 아래일 때만 일반 말. '가·한테·랑·씨' 가 붙으면 이름이다
_OR_NOUNS = frozenset("여유나 공유나 소유나 권유나 우유나 자유나 이유나".split())
_COPULA_NOUNS = frozenset("정보라 홍보라 이유라 사유라 여유라 소유라 공유라 권유라 우유라".split())
_OR_TAILS = ("", "도")
_COPULA_TAILS = ("", "도", "죠", "잖아", "잖아요")  # '는' 은 넣지 않는다: '정보라는' 은 실제 이름의 주제 꼴과 같다
# 사전 이름이 '하' 로 끝날 때 앞 두 글자가 용언 어간이면 '~하라고·~하네·~하에' 는 용언 (지시하라고 · 이동하라는)
_HA_STEMS = frozenset("고민 유지 이동 구성 표시 지시 제시 전시 주시 명시 예시 기준 변동 감동".split())

# '이유나' 는 흔한 실제 이름이라 '는·도' 는 앞에 이런 말이 있을 때만 '이유 + 나' 로 본다 (그 이유나 …)
_REASON_LEAD = ("그 ", "무슨 ", "어떤 ", "딱히 ", "별 ", "아무 ")
# 이름 글자 조합과 겹치는 몇몇 예외 낱말(고민하·유지하·이유하 …)은 위 목록에 넣지 않았다. 그 밖의 3음절 용언 어간+는(소리치는·기억나는·오히려는 …)은 낱말 그대로 적는다.
_EXACT_COMMON_WORDS = frozenset("오히려 기억나 소리치 신경쓰 서운해 서운하 한심해 정해두".split())

# 문법으로 용언임이 드러나는 3음절 + '는' (하는지는·정할지는·안된다는·모른다는 …). 낱말 목록이 아니라 '둘째 글자 + 끝 글자'로 본다.
# 둘째 글자가 이름에 쓰이지 않는 활용 음절일 때만 그대로 푼다. 끝 글자(지·자·다·라)만으로는 풀지 않는다 (민지·영자·유나·소라는 이름).
_NEVER_NAME_SECOND = set("는른되된될할했됐였었았겠있없")
_INFLECTION_END = set("다지자라")
# '하·한'은 이름 글자라(하나·구하라·한솔) 뒤 음절까지 정확히 볼 때만 푼다. 뒤에 서술어가 오면 _verb_context 가 이름으로 본다.
_GUARDED_INFLECTIONS = frozenset({"하지", "하자", "한다"})
_HA_FIRST = set("정전원변구심선편강연진위망안독탁권기성")  # '하다' 앞에 오는 한 글자 (정하자·전하지·심하다 …). 김하자·박하지 는 이름이다
_PREDICATE_END = set("다요까죠네")
# 성 글자로 시작하는 흔한 명사: 사람 조사가 붙어도 이름이 아니다. '이미지' 는 실제 이름이기도 해서 넣지 않는다.
_NOUNS_ANY_JOSA = frozenset("사람이 나한테 강아지 배우자 지인들 전문가 사용자 서비스 기차표 선택지 백엔드 제공자 서술어 인프라".split())
# 이름이 될 수 없는 용언 꼴 + '는' (기다리는·예쁘다는·지키려는 …)
_VERB_WORDS = frozenset(
    "기다리 마주치 함께하 공개하 구별되 구분하 도와주 주고받 추천받 어울리 이어지 부딪히 서성이 나타나 나타내 지키려 고맙다 예쁘다 고프다 사귀자 사귀려 나가려 나보다".split()
)
# '하' 로 끝나는 이름의 앞 글자 (민하·지하·연하 …). 용언 목록에 있어도 이 글자면 뒤에 꾸미는 명사가 올 때만 푼다.
_HA_NAME_SECOND = set("민은지승정윤인연주시진도유서영건태경동준세재수현소보규채예로루단선성희상청기율")
# 이름 끝 글자로 쓰이지 않는 용언 음절 (공유되는·지원받는·마주치는·마음먹는 …)
_NEVER_NAME_END = set("되받치쓰끼싶먹맞찾읽않앉웃잡믿씹묶섞찍놓겪")
# '~려는' 은 앞 글자가 이것일 때만 용언 (고치려는·나가려는 …). 미려·가려 같은 이름이 있다.
_RYEO_SECOND = set("치키기내우으리")
# '~다는' 은 앞 글자가 이름에 안 쓰는 형용사 음절일 때만 푼다 (고맙다는·나쁘다는). 바다·루다 같은 이름이 있다. '~하다는' 은 뒤에 꾸미는 말이 올 때만.
_DA_SECOND = set("맙쁘프렵럽겹습툴엽깝섭쉽덥춥")
# 'OO하는' 뒤에 와서 용언임을 드러내는 말. 낱말 끝까지 맞아야 한다 ('거의·편의점·데이트·걸 그룹·중3' 은 아니다).
# '사람이 착해·모습이 멋있어' 처럼 'OO는' 뒤에 주어로도 오는 꼴은 뒤에 있·없·많 이 올 때만 친다.
_MODIFIED_NOUN = re.compile(
    r"(?:것(?:[은이을도만에과의]|이다|입니다|이에요|이었다|이라고|처럼|보다|부터|까지|인지|인데)?|게|거(?:야|예요|였어|지|라고|니까)?|건(?:지|데)?|걸(?! ?그룹)|듯(?:이|한|하다|했다)?"
    r"|중(?:에|이다|이야|이에요|이라|이라고|이라서|이었다|이었어요|인데)|편(?:이다|이야|이에요|이라|이라서|이었다|이었어요|인데)|동안(?:에|은|에는|에도)?"
    r"|(?:사람|방식|방법|과정|모습|상황|이유|느낌)(?:들?(?:을|를|도|만|과|와|의|에|에서|에게|한테|으로|로|처럼|보다|이랑|랑)|들|[이가은는] ?(?:있|없|많)[가-힣]*)?)(?![가-힣0-9])"
)


_SAID = re.compile(r" ?(?:말|얘기|이야기|소리|생각|뜻)(?:[은이을를도로]|으로)?(?![가-힣])")  # 심하다는 말 · 편하다는 생각


def _before_modified(m: re.Match) -> bool:
    """뒤에 용언이 꾸미는 명사가 오는지. 이미 가린 자리([이름])는 명사로 치지 않는다: '정보라는 [이름]한테' 의 앞도 사람이다.
    그래서 뒤가 가려지면 앞이 다음 번에 더 가려질 수 있다. mask_names 가 더 바뀌지 않을 때까지 반복하므로 결과는 같다."""
    return bool(_MODIFIED_NOUN.match(m.string[m.end():].lstrip(" ")))


def _before_predicate(m: re.Match) -> bool:
    """바로 뒤 낱말이 서술어(…다/요/까/죠/네)인지. 용언 뒤에만 오는 말은 서술어로 치지 않는다:
    '것이다/것입니다'(안심하는 것이다), 그리고 '~지는' 뒤의 '않·못하'(정하지는 않았다).
    '못' 만으로는 풀지 않는다 — 'OO는 못 온대요' 처럼 이름 뒤에 흔히 온다."""
    rest = m.string[m.end():].lstrip(" ")
    if rest.startswith(("것이", "것입")) or (m.group("y") == "지" and rest.startswith(("않", "못하", "못했", "못한", "못할"))):
        return False
    nxt = rest.split(" ", 1)[0].rstrip(".,!?~…")
    return bool(nxt) and nxt[-1] in _PREDICATE_END


def _verb_context(m: re.Match) -> bool:
    """용언 어간 + '는' 꼴인지: 조사가 정확히 '는' 이고, 바로 뒤 낱말이 서술어(…다/요/까/죠/네)로 끝나지 않을 때만 용언으로 본다.
    '가·이가·한테·랑·에게' 처럼 이름 조사가 붙은 꼴과, '~하는' 뒤에 서술어가 바로 오는 꼴('조정하는 늦었다')은 이름으로 보호한다 (모호하면 이름)."""
    if m.group(0)[len(m.group("word")):] != "는":
        return False
    if m.group("y") != "하" or m.group("word") in _EXACT_COMMON_WORDS:
        return True  # 부사·활용꼴(정확히는·오히려는·서운해는 …)은 이름 글자로 쓰이지 않는다
    return not _before_predicate(m)


def _followed_by_honorific(m: re.Match) -> bool:
    return m.string[m.end():].lstrip().startswith(("씨", "님"))


def _is_noun_suffix(m: re.Match, w: str, josa: str) -> bool:
    """'여유 + 나' · '정보 + 라는' 처럼 낱말 뒤에 말이 붙은 것인지. 두 규칙이 같이 쓴다."""
    if _followed_by_honorific(m):
        return False
    if w == "이유나" and josa:
        return josa in _OR_TAILS and m.string[: m.start()].endswith(_REASON_LEAD)
    return (w in _OR_NOUNS and josa in _OR_TAILS) or (w in _COPULA_NOUNS and josa in _COPULA_TAILS)


def _is_common_end(w: str, josa: str) -> bool:
    """'에·게·서·로·도·은·는·의' 로 끝나는 3음절이 일반 말인지. 이 끝 글자를 가진 이름(민서·지은 …)이 있으므로 조사를 보고 좁게 푼다."""
    y = w[2]
    if y == "서":
        return w[1] in _SEO_SECOND or w in _SEO_WORDS
    if josa == "는":
        return True
    if josa == "가" and y in "은는":
        return True  # '-은가·-는가' 물음. 받침 있는 이름 뒤에는 '가' 가 아니라 '이가' 가 온다
    return w in _END_WORDS


def _is_common(m: re.Match) -> bool:
    w = m.group("word")
    josa = m.group(0)[len(w):]
    if w in COMMON_WORDS or w[:2] in COMMON_WORDS or _is_noun_suffix(m, w, josa):
        return True
    if w in _NOUNS_ANY_JOSA or (w == "사람과" and josa == "는"):
        return True
    if josa == "는":
        if w in _VERB_WORDS:
            return True
        if w[2] in _NEVER_NAME_END or (w[2] == "려" and w[1] in _RYEO_SECOND) or (w[2] == "다" and w[1] in _DA_SECOND):
            return True
        if w[1:] == "하다" and w[0] in _HA_FIRST:
            return _before_modified(m) or (w[0] not in "강정연" and bool(_SAID.match(m.string, m.end())))
        if w[2] == "하" and w[:2] in HADA_VERBS:
            if w[1] in _HA_NAME_SECOND or w[1:] in GIVEN_NAMES:  # 고민하·연기하: 이름(민하·기하)이기도 하다
                return _before_modified(m)
            return not _before_predicate(m)
    if m.group("y") in _NOT_NAME_END:
        return _is_common_end(w, josa)
    if w in _EXACT_COMMON_WORDS or (w[:2] in _HADA_STEMS and m.group("y") in _HADA_ENDS):
        return _verb_context(m)
    if m.group(0)[len(w):] != "는":
        return False  # 활용형 예외는 '는' 에만. '가·이가·한테·랑·에게' 는 항상 이름
    if w[1] in _NEVER_NAME_SECOND and w[2] in _INFLECTION_END:
        return True
    if w[1:] in _GUARDED_INFLECTIONS and w[0] in _HA_FIRST:
        return not _before_predicate(m)
    return False


def _is_common_dict(m: re.Match) -> bool:
    """사전 이름 꼴인데 일반 말로 볼 것."""
    w, josa = m.group("word"), m.group("josa")
    if w in COMMON_WORDS or w in _NOT_NAMES or w in _SEO_WORDS:
        return True
    if _is_noun_suffix(m, w, josa):
        return True
    if not josa and w in _BARE_NOUNS:
        return not _followed_by_honorific(m)
    if m.group("given").endswith("하"):
        if josa == "나":
            return True  # '고민하나 …' 같은 용언
        if w[:2] in _HA_STEMS and josa.startswith(("라", "네", "에")):
            return True
    if josa == "는" and len(w) == 3 and w[2] not in _NOT_NAME_END:  # 용언 예외만 2)번과 똑같이 (끝 글자 예외는 사전 이름에 안 쓴다)
        old = _NAME.match(m.string, m.start())
        return bool(old) and w[:2] not in COMMON_WORDS and _is_common(old)  # 앞 두 글자 일치(장소·연락 …)는 사전 이름에 안 쓴다
    return False


def _sub_dict(m: re.Match) -> str | None:
    """가릴 때의 대체문 (자리표시자는 호출자가 채운다). 안 가리면 None."""
    if _is_common_dict(m):
        return None
    josa = m.group("josa")
    return "" if josa in _EATEN_JOSA else josa


def _mask_once(text: str, placeholder: str) -> tuple[str, int]:
    n = 0

    def by_dict(m: re.Match) -> str:
        nonlocal n
        rest = _sub_dict(m)
        if rest is None:
            return m.group(0)
        n += 1
        return placeholder + rest

    def by_shape(m: re.Match) -> str:
        nonlocal n
        if _is_common(m):
            return m.group(0)
        n += 1
        return placeholder

    out = _DICT.sub(by_dict, text)
    return _NAME.sub(by_shape, out), n


def mask_names(text: str, placeholder: str = "[이름]") -> tuple[str, int]:
    """이름꼴을 자리표시자로 바꾼다. 흔한 낱말은 건드리지 않는다.
    가·는·한테·랑·에게 류 조사는 함께 바뀌고('김민수가 늦었다' → '[이름] 늦었다'), 그 밖의 조사는 남는다('김민수의' → '[이름]의')."""
    out, total = text or "", 0
    while True:  # 더 가릴 것이 없을 때까지: 결과를 다시 넣어도 바뀌지 않는다 (한 번 돌 때마다 이름이 줄어 반드시 끝난다)
        out, n = _mask_once(out, placeholder)
        if not n:
            return out, total
        total += n


def signals(text: str) -> list[str]:
    s = _PLACEHOLDER.sub(" ", text or "")
    out: list[str] = []
    if _DIGITS.search(s) or any(len(re.sub(r"\D", "", m.group(0))) >= 9 for m in _SPLIT.finditer(s)):
        out.append("DIGITS")
    if "@" in s:
        out.append("AT")
    if _URL.search(s):
        out.append("URL")
    for m in _SNS.finditer(s):
        ident = m.group(1)
        if re.search(r"[\d_.]", ident) or len(ident) >= 6:
            out.append("SNS_ID")
            break
    if mask_names(text or "")[1]:  # 판정을 따로 두지 않는다: 늘 mask_names 와 같다 (자리표시자를 지우지 않은 원문으로)
        out.append("NAME")
    return out


def strings_of(obj):
    """중첩 dict/list 안의 모든 문자열 (키는 제외)."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings_of(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from strings_of(v)


def find_residual(obj) -> list[str]:
    found: list[str] = []
    for t in strings_of(obj):
        for k in signals(t):
            if k not in found:
                found.append(k)
    return found
