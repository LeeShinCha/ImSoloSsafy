import { themeArt } from './theme.js';
import { CHARACTERS } from '../../app/src/content/characters.ts';

const CHARACTER_PROFILES = {
  M01: {
    palace: '약속은 어기지 않는 무심 양반',
    personality: '말수가 적어 속을 알기 어렵지만, 함께 걷자고 한 날짜는 달력보다 잘 기억해요.',
    traits: '장날에 보자고 한 한마디를 잊지 않고, 약속날이면 늘 먼저 다리 앞에 와 있어요.',
  },
  M02: {
    palace: '마지막 한입 건네는 주막 돌쇠',
    personality: '배고프다는 말을 들으면 누구보다 먼저 주막으로 뛰어가요.',
    traits: '따끈한 찐빵을 반으로 갈라 큰 쪽을 슬쩍 건네는 게 마음 쓰는 방식이에요.',
  },
  M03: {
    palace: '사소한 말도 기억하는 책방 선비',
    personality: '말보다 듣기에 익숙하고, 지나가듯 꺼낸 말도 오래 간직하는 선비예요.',
    traits: '바쁜 일이 끝나는 날을 기억하고 있다가 약속하지 않았어도 책방 앞에 나와 있어요.',
  },
  M04: {
    palace: '좋아하면 온 장터가 아는 왈패',
    personality: '기쁜 소식이 들리면 장터가 떠들썩할 만큼 제 일처럼 좋아하는 사람이에요.',
    traits: '마음을 숨기는 데 서툴러 상대가 힘든 날에도 제일 먼저 달려와 곁에 있어 줘요.',
  },
  M05: {
    palace: '말없이 평상 자리를 내주는 정원지기',
    personality: '마음을 말로 풀어내는 건 어색하지만, 같이 쉴 자리부터 마련하는 사람이에요.',
    traits: '나란히 앉아 바람을 듣고, 상대가 얘기할 준비가 될 때까지 조용히 기다려 줘요.',
  },
  M06: {
    palace: '연서에 향을 담는 향낭 상인',
    personality: '손님에게 작은 향낭을 지어 주면서도, 좋아하는 이에게는 향 하나를 고르는 데 며칠을 써요.',
    traits: '기념일이면 첫 만남에 맡았던 향을 향낭에 담고, 안쪽에 손편지 한 장을 숨겨요.',
  },
  M07: {
    palace: '사과할 틈부터 만드는 장터 목수',
    personality: '무언가 어긋나면 탓할 사람부터 찾기보다 두 사람이 당장 할 수 있는 일을 찾아요.',
    traits: '다툰 뒤 먼저 평상을 고쳐 놓고 같이 앉자고 해요. 가끔은 해결책보다 위로가 필요하다는 걸 배워가요.',
  },
  M08: {
    palace: '샛길까지 지도에 그려 두는 길잡이',
    personality: '길을 헤매는 시간까지 아껴 함께 있고 싶어서 쉴 곳과 샛길을 미리 살펴 둬요.',
    traits: '잔칫집이 붐빌 때 갈 두 번째 장소도 정해 두지만, 갑자기 길을 바꾸면 마음을 가다듬을 시간이 필요해요.',
  },
  M09: {
    palace: '비 오면 나루에 먼저 나오는 사공',
    personality: '필요하면 부르라는 말보다 몇 시에 나루로 갈지 정하는 게 먼저예요.',
    traits: '배가 뜨지 않는 날에도 비를 맞으며 기다려요. 걱정이 커도 상대가 스스로 정할 여지를 주려고 해요.',
  },
  M10: {
    palace: '같은 매듭만 슬쩍 건네는 노리개 상인',
    personality: '매대 한편에 같은 빛깔 매듭 두 개를 내어놓고 모른 척 상대의 눈을 살피는 사람이에요.',
    traits: '좋아한다는 대신 취향이 비슷하다고 농담해요. 중요한 순간엔 장난기 없이 마음을 전하려고 해요.',
  },
  F01: {
    palace: '말끝까지 곱씹는 서책방 아씨',
    personality: '답이 늦으면 시각보다 헤어질 때 들은 말끝을 먼저 떠올리는 조용한 관찰자예요.',
    traits: '신경 쓰이는 말은 혼자 뜻을 짐작하기보다 다음에 만나 까닭을 물을 때 마음이 놓여요.',
  },
  F02: {
    palace: '못 먹는 나물도 기억하는 주막 마님',
    personality: '한 상 차릴 때 누구 입맛인지 먼저 떠올려요. 손님이 모르는 재료까지 꼼꼼히 살펴요.',
    traits: '장에 단골 좌판이 쉬면 두 번째 갈 좌판과 골목부터 일러줘요. 선택할 때 상대의 생각도 물으려 해요.',
  },
  F03: {
    palace: '차 한 잔 더 내오는 다정 마님',
    personality: '누가 부탁하기도 전에 빈 찻잔을 보고 조용히 다시 채워 주는 사람이에요.',
    traits: '목이 아프단 말이 마음에 남으면 다음 날 따뜻한 차를 두 잔 끓여 둬요.',
  },
  F04: {
    palace: '진심 한마디에 설레는 궁궐 여왕',
    personality: '겉으론 흔들리지 않는 여왕이지만, 가까운 사람이 자기 마음을 알아준 말에는 금세 얼굴이 풀려요.',
    traits: '힘든 날엔 전에 받은 짧은 편지를 다시 펼쳐 봐요. 막연한 칭찬보다 자기 행동을 알아준 말에 마음이 가요.',
  },
  F05: {
    palace: '새침한 척 기대는 달빛 악사',
    personality: '말할 때는 새침해 보여도 함께 듣고 싶은 가락을 고르는 데 누구보다 오래 걸려요.',
    traits: '달 밝은 길을 걷다가 말없이 어깨를 기댈 때 마음이 가장 솔직해져요.',
  },
  F06: {
    palace: '좋은 소식에 꽃부터 꺼내는 꽃장수',
    personality: '리본을 푸는 순간의 설렘까지 즐기고, 소식을 가져온 사람도 자연스레 주인공으로 만들어요.',
    traits: '좋은 일이 들리면 그날 꽃 한 다발을 묶어요. 상대가 어떤 축하를 좋아하는지 살피면 더 잘 맞아요.',
  },
  F07: {
    palace: '약초 주머니부터 여는 약방 아씨',
    personality: '말로 걱정을 오래 늘어놓기보다 가방에 챙겨 둔 약초와 천 조각부터 꺼내요.',
    traits: '신발에 발이 쓸렸다는 걸 알면 주머니를 열어 천을 둘러 줘요. 일을 마친 뒤에는 조용한 시간이 필요해요.',
  },
  F08: {
    palace: '골목의 빛을 담는 장터 화원',
    personality: '흔한 골목에서도 둘이 처음 보는 빛과 색을 찾아 작은 그림으로 남겨요.',
    traits: '걷다가 재미난 좌판을 만나면 지도를 접어요. 계획을 바꾸기 전에 상대도 같이 보고 싶은지 물어요.',
  },
  F09: {
    palace: '막배 뜰 때까지 들어주는 나루 아씨',
    personality: '마지막 배가 올 때까지 남은 시간도 좋은 사람의 이야기에 내어 줄 수 있어요.',
    traits: '같이 걸으며 하루를 듣고, 혼자 있고 싶다는 날엔 조금 떨어져서 응원하는 법을 연습해요.',
  },
  F10: {
    palace: '같은 빛 비단을 슬쩍 내주는 비단 상인',
    personality: '좋아하는 사람이 고른 나비색 비단을 기억했다가, 닮은 색을 자기 몫으로 따로 챙겨요.',
    traits: '같은 빛깔 끈을 묶어 보고 상대가 눈치채는지 웃으며 기다려요. 중요한 때에는 원하는 걸 솔직히 말해요.',
  },
};

export function charName(code) {
  if (!Object.prototype.hasOwnProperty.call(CHARACTER_PROFILES, code)) return '';
  return CHARACTER_PROFILES[code].palace;
}

export function describeCharacter(code) {
  const { personality, traits } = CHARACTER_PROFILES[code];
  return { personality, traits };
}

export function artKey(code) {
  return Object.prototype.hasOwnProperty.call(CHARACTERS, code) ? `character-${code}` : 'character-M06';
}

export const art = code => themeArt(artKey(code));
