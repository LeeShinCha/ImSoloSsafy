// 테스트마다 다른 화면. 폴더를 만들고 여기에 한 줄 더하면 그 화면이 나온다. 없으면 공통 화면(classic.js)이 나온다.
// 화면 하나는 show(game) 함수다. game 이 주는 것은 game.js 맨 위에 적었다.
import catButler from './cat-butler/index.js';
import firstImpression from './first-impression/index.js';
import officeRomance from './office-romance/index.js';
import relationshipBalance from './relationship-balance/index.js';

export const SHOWS = {
  'cat-butler': catButler,
  'first-impression': firstImpression,
  'office-romance': officeRomance,
  'relationship-balance': relationshipBalance,
};
