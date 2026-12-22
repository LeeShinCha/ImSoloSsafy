// 장면마다의 연출표. 채점·문항과 떨어져 있어 여기만 고치면 움직임이 바뀐다.
//   [장소, 시간·날씨, 소품, 움직임(fx), 카메라(cam), 질문 직전의 순간(beat), 무엇을 보여 주는지]
// 이어지는 장면끼리는 장소+소품, 움직임, 카메라, 순간이 모두 달라야 한다(logic.test.js 가 검사).
const S = (place, time, prop, fx, cam, beat, about) => ({ place, time, prop, fx, cam, beat, about });

export const MOTION = {
  'first-impression': {
    cover: S('entry', 'dusk', 'nametag', 'fireflies', 'drift', '', '빈 쪽지 위로 불빛이 떠다닌다'),
    scenes: [
      S('entry', 'day', 'suitcase', 'petals', 'push', 'door', '벚꽃잎이 날리는 현관문이 활짝 열린다'),
      S('dining', 'dusk', 'bowls', 'steam', 'panRight', 'spotlight', '김 오르는 식탁을 훑다가 빈자리에 빛이 머문다'),
      S('living', 'gold', 'nametag', 'dust', 'pullOut', 'ripple', '모두의 시선이 나에게 모인다'),
      S('entry', 'rain', 'umbrella', 'rain', 'tiltDown', 'knock', '비가 쏟아지고 문이 쿵 흔들린다'),
      S('desk', 'day', 'memo', 'sunbeam', 'panLeft', 'write', '햇살 아래 메모지에 빈칸 네 개가 그어진다'),
      S('yard', 'day', 'camera', 'petals', 'pullOut', 'flash', '꽃잎 사이로 카메라 플래시가 터진다'),
      S('kitchen', 'night', 'dishes', 'bubbles', 'tiltUp', 'glint', '비눗방울이 떠오르고 접시가 반짝인다'),
      S('corridor', 'night', 'lantern', 'fireflies', 'push', 'lightsoff', '복도 불이 하나씩 꺼진다'),
    ],
    results: [
      S('dining', 'gold', 'cushion', 'sunbeam', 'push', '', '햇살이 빈 방석을 비춘다'),
      S('window', 'dusk', 'notebook', 'dust', 'panLeft', '', '창가 수첩 위로 빛 먼지가 떠다닌다'),
      S('living', 'day', 'confetti', 'sparkle', 'swing', '', '거실이 웃음으로 들썩인다'),
      S('yard', 'dusk', 'letter', 'petals', 'pullOut', '', '초대장 주위로 꽃잎이 흩날린다'),
    ],
  },
  'cat-butler': {
    cover: S('desk', 'gold', 'cat', 'tail', 'push', '', '고양이가 꼬리를 흔들며 책상 앞에 앉아 있다'),
    scenes: [
      S('bed', 'dawn', 'pillow', 'sunbeam', 'tiltUp', 'paw', '아침 햇살 속에서 앞발이 화면을 톡 친다'),
      S('desk', 'day', 'laptop', 'keys', 'panLeft', 'thud', '글자가 떠오르다 고양이가 털썩 눕는다'),
      S('living', 'day', 'box', 'dust', 'push', 'eyes', '상자 안에서 두 눈이 켜진다'),
      S('living', 'night', 'sofa', 'shadow', 'panRight', 'bell', '낯선 그림자가 지나가고 초인종이 울린다'),
      S('window', 'day', 'bird', 'petals', 'pullOut', 'flutter', '새가 창밖을 가로질러 난다'),
      S('entry', 'dusk', 'shoes', 'dash', 'push', 'door', '현관까지 질주하고 문이 열린다'),
      S('corner', 'night', 'cushion', 'tail', 'tiltDown', 'spotlight', '꼬리만 흔들며 새 침대를 외면한다'),
      S('living', 'dusk', 'lamp', 'zzz', 'drift', 'lightsoff', '새근새근 잠들고 스탠드가 어두워진다'),
    ],
    results: [
      S('bed', 'gold', 'cat', 'zzz', 'push', '', '온열매트가 된 고양이가 잠든다'),
      S('corridor', 'day', 'doorajar', 'sunbeam', 'panRight', '', '열어 둔 문틈으로 햇살이 든다'),
      S('kitchen', 'day', 'bowls', 'sparkle', 'tiltDown', '', '채워 둔 물그릇이 반짝인다'),
      S('living', 'gold', 'tower', 'dash', 'swing', '', '상자 복층 사이를 우다다 달린다'),
    ],
  },
  'relationship-balance': {
    cover: S('desk', 'dawn', 'calendar', 'petals', 'drift', '', '창가 달력 위로 꽃잎이 날린다'),
    scenes: [
      S('desk', 'day', 'phone', 'clock', 'push', 'notify', '초침이 돌고 채팅창이 뜬다'),
      S('wall', 'gold', 'calendar', 'sunbeam', 'panRight', 'flip', '토요일 칸이 있는 장으로 달력이 넘어간다'),
      S('shop', 'day', 'gifts', 'bokeh', 'panLeft', 'glint', '진열대를 지나다 물건 하나가 반짝인다'),
      S('desk', 'dusk', 'easel', 'paint', 'pullOut', 'write', '붓 자국이 번지며 그림이 그려진다'),
      S('bed', 'rain', 'calendar', 'rain', 'tiltDown', 'strike', '비 오는 날, 약속 위에 취소선이 그어진다'),
      S('dining', 'gold', 'plates', 'steam', 'push', 'spotlight', '김 나는 두 접시 중 하나에 빛이 머문다'),
      S('bed', 'night', 'phone', 'typing', 'drift', 'notify', '입력 중 점이 깜빡이다 짧은 답이 온다'),
      S('cafe', 'dusk', 'cups', 'cityglow', 'pullOut', 'flash', '불 켜진 창밖 풍경, 친구들과 사진을 찍는다'),
      S('dining', 'snow', 'bubbletalk', 'fog', 'push', 'ripple', '하려던 말이 입김처럼 흐려진다'),
      S('bed', 'dusk', 'letter', 'stars', 'tiltUp', 'lightsoff', '별이 뜨고 방의 불이 꺼진다'),
      S('wall', 'autumn', 'stickers', 'leaves', 'panLeft', 'flip', '낙엽과 함께 겹친 스티커가 넘어간다'),
      S('desk', 'night', 'cart', 'typing', 'focus', 'notify', '흐린 화면이 또렷해지며 답을 기다린다'),
    ],
    results: [
      S('window', 'dawn', 'cup', 'steam', 'push', '', '혼자 마시는 차에서 김이 오른다'),
      S('wall', 'day', 'stickers', 'sunbeam', 'panRight', '', '두 색 스티커 위로 햇살이 지난다'),
      S('yard', 'gold', 'bench', 'leaves', 'pullOut', '', '벤치 위로 나뭇잎이 내려앉는다'),
      S('window', 'night', 'phone', 'stars', 'drift', '', '창밖 별빛 아래 휴대폰이 놓여 있다'),
    ],
  },
  marriage: {
    cover: S('yard', 'gold', 'crate', 'dust', 'pullOut', '', '현관 앞을 막은 거대한 식탁 상자 위로 빛 먼지가 떠다닌다'),
    scenes: [
      S('entry', 'dawn', 'crate', 'petals', 'push', 'thud', '봄 꽃잎 속에서 식탁이 문틀에 쿵 걸린다'),
      S('dining', 'dusk', 'passbook', 'dust', 'panRight', 'notify', '월급 알림 두 개가 동시에 뜬다'),
      S('kitchen', 'night', 'fan', 'breeze', 'tiltDown', 'ripple', '선풍기 바람 사이로 수도꼭지 물방울이 떨어진다'),
      S('living', 'day', 'calendar', 'sunbeam', 'pullOut', 'notify', '한낮의 거실에 초대 메시지가 겹쳐 온다'),
      S('kitchen', 'dusk', 'pot', 'steam', 'panLeft', 'bell', '냄비가 끓는데 초인종이 울릴 듯 흔들린다'),
      S('dining', 'autumn', 'stew', 'leaves', 'push', 'spotlight', '창밖에 낙엽, 식어 가는 찌개에 시선이 멈춘다'),
      S('living', 'rain', 'sofa', 'rain', 'drift', 'notify', '비 오는 밤, 친구의 부탁이 도착한다'),
      S('split', 'night', 'phones', 'cityglow', 'panRight', 'link', '떨어진 두 방이 한 줄의 빛으로 이어진다'),
      S('dining', 'snow', 'laundry', 'snow', 'tiltUp', 'ripple', '창밖엔 눈, 개던 빨래 위로 침묵이 번진다'),
      S('dining', 'night', 'cake', 'candle', 'push', 'lightsoff', '방이 어두워지고 촛불 하나만 흔들린다'),
    ],
    results: [
      S('kitchen', 'gold', 'memo', 'sunbeam', 'push', '', '메모 붙은 냉장고에 햇살이 든다'),
      S('dining', 'gold', 'stew', 'steam', 'pullOut', '', '식지 않은 국에서 김이 오른다'),
      S('entry', 'night', 'keys', 'sparkle', 'panLeft', '', '열쇠 두 개가 나란히 반짝인다'),
      S('window', 'snow', 'chairs', 'snow', 'push', '', '의자 두 개 너머로 눈이 내린다'),
      S('dining', 'dusk', 'cake', 'candle', 'tiltDown', '', '반쯤 먹은 케이크 옆 촛불이 흔들린다'),
    ],
  },
  empress: {
    cover: S('throne', 'snow', 'crown', 'snow', 'drift', '', '눈발 속에서 유리 왕관이 빛난다'),
    scenes: [
      S('chamber', 'night', 'crown', 'candle', 'push', 'glint', '흔들리는 촛불에 왕관 속 도장이 반짝인다'),
      S('throne', 'gold', 'scroll', 'dust', 'tiltDown', 'door', '알현실의 큰 문이 열리며 빛이 쏟아진다'),
      S('study', 'night', 'drawer', 'moon', 'panLeft', 'thud', '달빛 아래 서랍 바닥이 덜컹 열린다'),
      S('ballroom', 'gold', 'mask', 'sparkle', 'swing', 'spotlight', '샹들리에가 흔들리고 두 사람에게 조명이 모인다'),
      S('corridor', 'dusk', 'decree', 'torch', 'panRight', 'bell', '횃불이 일렁이고 자정의 종이 울린다'),
      S('garden', 'snow', 'mask', 'snow', 'pullOut', 'lightson', '눈 덮인 정원 너머로 배의 불빛이 켜진다'),
      S('study', 'dawn', 'pages', 'sunbeam', 'push', 'join', '세 장의 종이가 미끄러져 하나로 맞춰진다'),
      S('cabin', 'dusk', 'keys', 'waves', 'swing', 'strike', '배가 일렁이고 혼인 조항에 굵은 줄이 그어진다'),
      S('throne', 'day', 'podium', 'banners', 'tiltUp', 'spotlight', '깃발이 나부끼고 단상에 빛이 내린다'),
      S('harbor', 'dawn', 'ship', 'fog', 'pullOut', 'lightson', '안개가 걷히며 배의 등불이 켜진다'),
    ],
    results: [
      S('throne', 'dawn', 'treaty', 'banners', 'push', '', '두 나라 깃발 아래 서명이 놓인다'),
      S('window', 'gold', 'crown', 'sparkle', 'panRight', '', '왕관이 벽에 무지갯빛을 흩뿌린다'),
      S('harbor', 'day', 'helm', 'waves', 'swing', '', '파도에 맞춰 키가 기운다'),
      S('throne', 'gold', 'ballot', 'dust', 'pullOut', '', '뒤집힌 왕관에 표가 떨어진다'),
      S('harbor', 'gold', 'ship', 'waves', 'panLeft', '', '해 뜨는 바다로 배가 나아간다'),
    ],
  },
  'office-romance': {
    cover: S('desk', 'dusk', 'monitor', 'cityglow', 'drift', '', '퇴근 직전 창밖 불빛이 하나씩 켜진다'),
    scenes: [
      S('office', 'dusk', 'monitor', 'typing', 'push', 'notify', '입력 중 표시 뒤 팀 채널에 말풍선이 뜬다'),
      S('elevator', 'night', 'floors', 'floors', 'tiltDown', 'door', '층 불빛이 흘러내리고 문이 닫혔다 열린다'),
      S('bed', 'night', 'map', 'stars', 'panLeft', 'notify', '별 뜬 밤, 약속 장소 후보가 도착한다'),
      S('pantry', 'day', 'coffee', 'steam', 'panRight', 'knock', '커피가 내려지다 누군가 불쑥 다가온다'),
      S('street', 'gold', 'people', 'bokeh', 'pullOut', 'spotlight', '거리 불빛 속에서 아는 얼굴이 드러난다'),
      S('office', 'day', 'codes', 'code', 'push', 'write', '코드가 흐르다 한 줄에 밑줄이 그어진다'),
      S('office', 'night', 'alert', 'alarm', 'swing', 'thud', '경고등이 깜빡이고 화면이 쿵 흔들린다'),
      S('bed', 'rain', 'phone', 'typing', 'focus', 'notify', '흐린 화면이 또렷해지고 짧은 답이 온다'),
      S('street', 'night', 'busstop', 'traffic', 'panRight', 'lightson', '차 불빛이 지나가고 버스 전광판이 켜진다'),
      S('street', 'dusk', 'building', 'cityglow', 'pullOut', 'ripple', '창문 불이 하나둘 꺼지는 회사 앞에 둘만 남는다'),
    ],
    results: [
      S('street', 'gold', 'phone', 'petals', 'push', '', '전송된 메시지 위로 꽃잎이 날린다'),
      S('subway', 'night', 'seats', 'traffic', 'panRight', '', '지나친 역의 불빛이 창밖으로 흐른다'),
      S('street', 'dusk', 'clockface', 'clock', 'pullOut', '', '여섯 시를 지나는 시계 아래에서 만난다'),
      S('street', 'night', 'bubbletalk', 'stars', 'push', '', '별빛 아래 읽음 1이 뜬다'),
      S('pantry', 'gold', 'coffee', 'steam', 'panLeft', '', '월요일 아침 커피에서 김이 오른다'),
    ],
  },
};

/** 앞쪽에 따로 겹치면 좋은 그림(선택). 배경이 투명한 webp 를 두고 art.js 의 FRONT 에 이름을 적는다. */
export const FRONT_IDEAS = {
  'first-impression-02': '화면 아래쪽에 흐릿하게 걸친 반찬 그릇과 수저 (배경 투명)',
  'first-impression-06': '왼쪽 앞에 크게 걸친 벚꽃 가지 (배경 투명)',
  'cat-butler-03': '아래쪽에서 올라온 택배 상자 덮개 (배경 투명)',
  'cat-butler-05': '오른쪽 아래에 앉은 고양이 뒷모습 실루엣 (배경 투명)',
  'relationship-balance-08': '앞쪽에 흐릿한 커피잔 두 개 (배경 투명)',
  'marriage-01': '오른쪽 앞에 크게 걸친 식탁 다리와 상자 모서리 (배경 투명)',
  'marriage-10': '화면 아래 가운데의 케이크와 초 하나 (배경 투명)',
  'empress-04': '왼쪽 앞에 크게 지나가는 가면 쓴 무도회 손님의 어깨 (배경 투명)',
  'empress-10': '앞쪽 부두 난간과 밧줄 (배경 투명)',
  'office-romance-01': '앞쪽에 흐릿한 파티션 윗부분과 화분 (배경 투명)',
};

/** 고른 성향에 따라 장면 위에 뜨는 표시. 점수나 좋고 나쁨이 아니라 행동의 느낌만 보여 준다. */
const REACTION = {
  'first-impression': { sun: 'sun', watch: 'dots', humor: 'laugh', direct: 'bang' },
  'cat-butler': { close: 'heart', space: 'wind', ready: 'check', play: 'note' },
  marriage: { A: 'check', B: 'heart', C: 'key' },
  empress: { A: 'flag', B: 'heart', C: 'wind' },
  'office-romance': { A: 'bang', B: 'dots', C: 'check' },
};

// 연애 의존도는 답을 평가하는 것처럼 보이지 않게, 답이 아니라 질문마다 표시가 다르다
const BY_QUESTION = ['dots', 'pen', 'sun', 'note', 'wind', 'laugh', 'dots', 'sun', 'wind', 'heart', 'pen', 'key'];

export const reactionOf = (id, step, axis) => (id === 'relationship-balance' ? BY_QUESTION[step] : REACTION[id][axis]);

/** which: 'cover' | 장면 번호(0부터) | 'r1'… */
export function stageOf(id, which) {
  const work = MOTION[id];
  if (which === 'cover') return work.cover;
  return typeof which === 'number' ? work.scenes[which] : work.results[Number(which.slice(1)) - 1];
}
