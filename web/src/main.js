// 나는 쏠로싸피 웹 (구현점 1). 웹 시안의 화면 구성에 앱(app/)과 같은 서버 API·문구·캐릭터 자료를 쓴다.
import './style.css';
import { setOnAuthLost, tokens } from './api.js';
import { loginPage } from './auth.js';
import { privacyPage } from './privacy.js';
import { archivePage, dailyPage, homePage, typePage } from './home.js';
import { compatPage, feedPage, matchesPage, matchPage, sentPage } from './people.js';
import { dealbreakersPage, idealPage, joinPage, mePage, profilePage, top5Page, traitsPage } from './me.js';
import { loveResultPage, loveTestPage, manualPage, testHubPage, valuesPage, valueStatsPage } from './tests.js';
import { $, bindChips, closeModal, failed } from './ui.js';

const app = $('#app');
const NAV = [
  ['home', '광장'],
  ['test', '이상형 찾기'],
  ['feed', '추천'],
  ['matches', '매칭'],
];
// 메뉴 강조: 하위 화면이 어느 메뉴에 속하는지
const SECTION = {
  'love-test': 'test',
  'love-result': 'test',
  values: 'test',
  'value-stats': 'test',
  manual: 'test',
  archive: 'test',
  type: 'test',
  daily: 'home',
  match: 'matches',
  sent: 'matches',
  report: 'matches',
  join: 'me',
  me: 'me',
};

const signedOut = () => {
  location.hash = 'home';
  render();
};
setOnAuthLost(signedOut);

const ROUTES = {
  home: () => homePage(app),
  test: () => testHubPage(app),
  'love-test': ([p]) => loveTestPage(app, p === 'GIVE' ? 'GIVE' : 'RECEIVE'),
  'love-result': () => loveResultPage(app),
  values: () => valuesPage(app),
  'value-stats': () => valueStatsPage(app),
  manual: () => manualPage(app),
  archive: () => archivePage(app),
  type: ([code]) => typePage(app, code),
  daily: () => dailyPage(app),
  feed: () => feedPage(app),
  matches: () => matchesPage(app),
  sent: () => sentPage(app),
  match: ([id]) => matchPage(app, id),
  report: ([id]) => compatPage(app, id),
  join: () => joinPage(app),
  me: ([sub]) =>
    ({
      profile: () => profilePage(app),
      traits: () => traitsPage(app),
      ideal: () => idealPage(app),
      top5: () => top5Page(app),
      dealbreakers: () => dealbreakersPage(app),
    })[sub]?.() ?? mePage(app, signedOut),
};

async function render() {
  closeModal();
  const [page, ...args] = (location.hash.slice(1) || 'home').split('/');
  const nav = $('header nav');
  const profile = $('header .profile');
  if (page === 'privacy') {
    privacyPage(app); // 로그인 전에도 볼 수 있다
    return;
  }
  if (!tokens.get()) {
    nav.innerHTML = '';
    profile.hidden = true;
    await loginPage(app, () => {
      location.hash = 'home';
      render();
    });
    return;
  }
  const active = SECTION[page] ?? page;
  nav.innerHTML = NAV.map(([k, label]) => `<a href="#${k}" class="${active === k ? 'on' : ''}">${label}</a>`).join('');
  profile.hidden = false;
  profile.classList.toggle('on', active === 'me');
  try {
    await (ROUTES[page] ?? ROUTES.home)(args);
  } catch (e) {
    app.innerHTML = failed(e);
  }
}

$('#close').onclick = closeModal;
bindChips(document);
addEventListener('hashchange', () => {
  render();
  scrollTo(0, 0);
});
render();
