// 각 이미지의 네 보기를 왼쪽 위부터 읽는 순서로 연결한다.
const sheets = [
  ['연락 잘 되는 연인', '약속 잘 지키는 연인', '매일 짧게 통화하기', '주말에 길게 통화하기'],
  ['같이 프로젝트 하기', '서로 다른 팀 응원하기', '한강에서 자전거 타기', '집에서 영화 보기'],
  ['계획대로 여행하기', '즉흥으로 떠나기', '맛집 줄 서기', '단골집 바로 가기'],
  ['손편지 받기', '깜짝 선물 받기', '비 오는 날 카페 가기', '맑은 날 공원 걷기'],
  ['둘이 보드게임 하기', '친구들과 같이 놀기', '아침에 같이 운동하기', '저녁에 같이 산책하기'],
  ['다툰 날 바로 대화하기', '하루 쉬고 이야기하기', '서로 요리해 주기', '함께 요리 배우기'],
  ['취미가 똑같은 연인', '새 취미를 알려 주는 연인', '같이 일출 보기', '같이 노을 보기'],
];
const positions = ['top-left', 'top-right', 'bottom-left', 'bottom-right'];
const artByLabel = new Map(sheets.flatMap((labels, index) => {
  const file = index === 0 ? 'board-balance-1-polished.webp' : `board-balance-${index + 1}.webp`;
  return labels.map((label, quadrant) => [label, { file, position: positions[quadrant] }]);
}));

// 보기가 바뀐 문항은 내용이 맞는 그림을 다시 쓴다.
artByLabel.set('하루 중 짧게 자주 연락하기', artByLabel.get('연락 잘 되는 연인'));
artByLabel.set('하루에 한 번 길게 연락하기', artByLabel.get('주말에 길게 통화하기'));

export const choiceArt = label => artByLabel.get(label);
