// 테스트마다 다른 화면. 새 테스트는 폴더를 만들고 여기에 한 줄, lovetest.css 에 한 줄 더한다.
// 화면 하나는 show(game) 함수다. game 이 주는 것은 game.js 맨 위에 적었다.
import catButler from './cat-butler/index.js';
import empress from './empress/index.js';
import firstImpression from './first-impression/index.js';
import marriage from './marriage/index.js';
import officeRomance from './office-romance/index.js';
import relationshipBalance from './relationship-balance/index.js';

export const SHOWS = {
  'cat-butler': catButler,
  empress,
  'first-impression': firstImpression,
  marriage,
  'office-romance': officeRomance,
  'relationship-balance': relationshipBalance,
};
