// 사랑의 언어 5유형 설명 (T1-12). 팀이 쓴 초안이며 유명 테스트의 문장을 옮기지 않는다.
export type LoveType = {
  label: string;
  /** 유형을 나타내는 캐릭터 이름 */
  character: string;
  tags: string[];
  summary: string;
  /** 연애 스타일 */
  style: string;
  strength: string;
  caution: string;
  /** 어떻게 해 주면 좋은지 */
  tip: string;
  /** 같은 유형 말고도 잘 맞는 유형. 서로 같은 관계다 (A가 B와 맞으면 B도 A와 맞음) */
  good: string[];
  /** 표현 방식이 달라 맞춰 가면 좋은 유형. 이것도 서로 같은 관계다 */
  adjust: string[];
};

export const LOVE_TYPES: Record<string, LoveType> = {
  WORDS: {
    label: '인정하는 말',
    character: '다정한 응원단장',
    tags: ['#칭찬한마디', '#고마워', '#말로표현'],
    summary: '고맙다, 잘했다는 말 한마디에 마음이 채워져요.',
    style: '하루를 나누고 고마운 마음을 그때그때 말로 전하는 연애를 좋아해요.',
    strength: '상대의 좋은 점을 잘 찾아 말로 전해요.',
    caution: '무심한 말에 오래 마음이 쓰일 수 있어요.',
    tip: '작은 일에도 구체적으로 칭찬해 주세요.',
    good: ['QUALITY_TIME', 'GIFTS'],
    adjust: ['SERVICE', 'TOUCH'],
  },
  QUALITY_TIME: {
    label: '함께하는 시간',
    character: '느긋한 산책 친구',
    tags: ['#온전한집중', '#산책', '#대화'],
    summary: '서로에게 집중하는 시간이 가장 큰 선물이에요.',
    style: '특별한 장소보다 둘만의 편안한 시간을 자주 갖는 연애를 좋아해요.',
    strength: '같이 있는 순간에 진심을 다해요.',
    caution: '약속이 자주 미뤄지면 서운함이 쌓일 수 있어요.',
    tip: '짧더라도 휴대폰을 내려놓고 함께해 주세요.',
    good: ['WORDS', 'TOUCH'],
    adjust: ['GIFTS', 'SERVICE'],
  },
  GIFTS: {
    label: '선물',
    character: '세심한 기억 수집가',
    tags: ['#생각났어', '#작은정성', '#기념일'],
    summary: '값보다 나를 떠올렸다는 마음을 소중히 여겨요.',
    style: '작은 물건에 이야기를 담고 추억을 간직하는 연애를 좋아해요.',
    strength: '상대가 좋아하는 것을 잘 기억해 챙겨요.',
    caution: '기념일이 조용히 지나가면 섭섭할 수 있어요.',
    tip: '편의점 간식이라도 생각나서 샀다고 건네 보세요.',
    good: ['WORDS', 'SERVICE'],
    adjust: ['QUALITY_TIME', 'TOUCH'],
  },
  SERVICE: {
    label: '봉사',
    character: '든든한 해결사',
    tags: ['#행동으로', '#도와줄게', '#든든함'],
    summary: '말보다 직접 도와주는 행동에서 사랑을 느껴요.',
    style: '서로의 하루를 조금씩 덜어 주며 기대는 연애를 좋아해요.',
    strength: '필요한 것을 먼저 알아채고 움직여요.',
    caution: '혼자 다 떠안다가 지칠 수 있어요.',
    tip: '바쁜 날 할 일 하나를 덜어 주세요.',
    good: ['GIFTS', 'TOUCH'],
    adjust: ['WORDS', 'QUALITY_TIME'],
  },
  TOUCH: {
    label: '스킨십',
    character: '포근한 난로',
    tags: ['#손잡기', '#포옹', '#가까이'],
    summary: '손을 잡거나 안아 줄 때 마음이 편안해져요.',
    style: '가까이 앉아 온기를 나누는 편안한 연애를 좋아해요.',
    strength: '따뜻함을 몸으로 자연스럽게 전해요.',
    caution: '속도는 사람마다 달라요. 상대의 뜻을 먼저 물어보세요.',
    tip: '서로 편한 만큼, 만나고 헤어질 때 손을 잡아 보세요.',
    good: ['QUALITY_TIME', 'SERVICE'],
    adjust: ['WORDS', 'GIFTS'],
  },
};

export const DISCLAIMER = '유형과 궁합 설명은 참고용이며 연애 성공률이 아닙니다.';
