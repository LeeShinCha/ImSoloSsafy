// 사랑의 언어 5유형 설명 (T1-12). 팀이 쓴 초안이며 유명 테스트의 문장을 옮기지 않는다.
export type LoveType = {
  label: string;
  tags: string[];
  summary: string;
  strength: string;
  caution: string;
  /** 어떻게 해 주면 좋은지 */
  tip: string;
};

export const LOVE_TYPES: Record<string, LoveType> = {
  WORDS: {
    label: '인정하는 말',
    tags: ['#칭찬한마디', '#고마워', '#말로표현'],
    summary: '고맙다, 잘했다는 말 한마디에 마음이 채워져요.',
    strength: '상대의 좋은 점을 잘 찾아 말로 전해요.',
    caution: '무심한 말에 오래 마음이 쓰일 수 있어요.',
    tip: '작은 일에도 구체적으로 칭찬해 주세요.',
  },
  QUALITY_TIME: {
    label: '함께하는 시간',
    tags: ['#온전한집중', '#산책', '#대화'],
    summary: '서로에게 집중하는 시간이 가장 큰 선물이에요.',
    strength: '같이 있는 순간에 진심을 다해요.',
    caution: '약속이 자주 미뤄지면 서운함이 쌓일 수 있어요.',
    tip: '짧더라도 휴대폰을 내려놓고 함께해 주세요.',
  },
  GIFTS: {
    label: '선물',
    tags: ['#생각났어', '#작은정성', '#기념일'],
    summary: '값보다 나를 떠올렸다는 마음을 소중히 여겨요.',
    strength: '상대가 좋아하는 것을 잘 기억해 챙겨요.',
    caution: '기념일이 조용히 지나가면 섭섭할 수 있어요.',
    tip: '편의점 간식이라도 생각나서 샀다고 건네 보세요.',
  },
  SERVICE: {
    label: '봉사',
    tags: ['#행동으로', '#도와줄게', '#든든함'],
    summary: '말보다 직접 도와주는 행동에서 사랑을 느껴요.',
    strength: '필요한 것을 먼저 알아채고 움직여요.',
    caution: '혼자 다 떠안다가 지칠 수 있어요.',
    tip: '바쁜 날 할 일 하나를 덜어 주세요.',
  },
  TOUCH: {
    label: '스킨십',
    tags: ['#손잡기', '#포옹', '#가까이'],
    summary: '손을 잡거나 안아 줄 때 마음이 편안해져요.',
    strength: '따뜻함을 몸으로 자연스럽게 전해요.',
    caution: '속도는 사람마다 달라요. 상대의 뜻을 먼저 물어보세요.',
    tip: '서로 편한 만큼, 만나고 헤어질 때 손을 잡아 보세요.',
  },
};

export const DISCLAIMER = '유형과 궁합 설명은 참고용이며 연애 성공률이 아닙니다.';
