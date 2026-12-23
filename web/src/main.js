import { clearDrafts } from './drafts.js';
// 나는 쏠로싸피 웹. 인트로 → 유형 테스트 20문항 → 가입(결과 확인) → 처음 안내(밸런스 게임·상태 고르기) → 광장. 앱과 같은 서버 API를 쓴다.
import './style.css';
import './layout.css';
import './board.css';
import './ssagaeting.css';
import './flow.css';
import './map.css';
import './plays.css';
import './lantern.css';
import './palace-loading.css';
import './motion.css';
import './lovetest/lovetest.css';
import { api, setOnAuthLost, tokens } from './api.js';
import { loginPage } from './auth.js';
import { dailyBoardPage, dailyCommentsPage, dailyHistoryPage } from './board.js';
import { ssagaetingPage } from './ssagaeting.js';
import { privacyPage } from './privacy.js';
import { carryOver, claimedAnswers, claimGuest, dropGuest, dropStrangers, guestAnswers, leaveGuest, loginFirst, resultUnseen } from './guest.js';
import { introSeen, playIntro } from './intro.js';
import { forgetJourney, guestPage, journey, journeyDone, knownJourney, startPage, stopJoining } from './journey.js';
import { mapPage } from './map.js';
import { archivePage, balancePage, dailyPage, homePage, typePage } from './home.js';
import { playPage } from './plays.js';
import { lovetestPage } from './lovetests.js';
import { leaveCommunity, showCommunity } from './community.js';
import { refreshNews } from './news.js';
import { compatPage, feedPage, feedTabs, matchesPage, matchPage, sentPage } from './people.js';
import { dealbreakersPage, idealPage, joinPage, mePage, profilePage, top5Page, traitsPage } from './me.js';
import { loveResultPage, loveTestPage, manualPage, testHubPage, valuesPage, valueStatsPage } from './tests.js';
import { $, bindChips, closeModal, failed, head, loading } from './ui.js';
import { watchLoading } from './palace-loading.js';
import { playScene, startMotion } from './motion.js';

let app = $('#app');
/** 화면을 옮길 때마다 새 영역을 쓴다. 이전 화면이 늦게 받은 내용은 떼어 낸 영역에만 그려져 새 화면을 덮지 않는다. */
function freshApp() {
  const next = app.cloneNode(false);
  app.replaceWith(next);
  app = next;
}
const NAV = [
  ['home', '광장'],
  ['camp', '연애숙려캠프'],
  ['ssagaeting', '싸개팅'],
  ['matches', '매칭'],
  ['board', '게시판'],
];
// 메뉴 강조: 하위 화면이 어느 메뉴에 속하는지
const SECTION = {
  archive: 'home',
  type: 'home',
  daily: 'home',
  balance: 'home',
  play: 'home',
  lovetest: 'home',
  match: 'matches',
  sent: 'matches',
  report: 'matches',
  test: 'me',
  'love-test': 'me',
  'love-result': 'me',
  values: 'me',
  'value-stats': 'me',
  manual: 'me',
  join: 'me',
  me: 'me',
};

const signedOut = () => {
  leaveGuest();
  stopJoining();
  forgetJourney();
  if (location.hash === '#login') render();
  else location.hash = 'login';
};
setOnAuthLost(signedOut);
const signOut = async () => {
  const pair = tokens.get();
  if (pair) await api.post('/auth/logout', { refresh: pair.refresh }).catch(() => {});
  tokens.clear();
  signedOut();
};

const ROUTES = {
  home: () => homePage(app),
  start: ([sub]) => startPage(app, sub, signOut),
  // 구현점 3·4: 팀원 화면을 그대로 띄운다. 투표는 동의·비식별·작성자 확인·운영자 검수를 거친 사연만 나온다 (F3-07)
  camp: () => showCommunity(app, head('세상에 나쁜 인간은 없다', '연애숙려캠프'), 'cases'),
  board: ([sub, intent]) => {
    if (sub === 'history') return dailyHistoryPage(app);
    if (sub === 'comments') return dailyCommentsPage(app);
    if (sub === 'posts') {
      const postId = /^\d+$/.test(intent ?? '') ? Number(intent) : undefined;
      const back = postId ? '<a href="#board/posts">게시글 목록</a>' : '<a href="#board">익명게시판으로</a>';
      return showCommunity(app, head('익명게시판', '게시글', back), 'board', postId);
    }
    if (sub === 'ssagaeting') return location.replace(`#ssagaeting${intent ? '/' + intent : ''}`);
    return dailyBoardPage(app);
  },
  ssagaeting: ([sub]) => {
    if (sub === 'friends') return showCommunity(app, '', 'friends', 'finder');
    const titles = { blind: '5대5 블라인드 소개팅', intro: '친구 소개하기' };
    if (Object.hasOwn(titles, sub)) {
      const back = '<a href="#ssagaeting">싸개팅으로 돌아가기</a>';
      return showCommunity(app, head('싸개팅', titles[sub], back), 'friends', sub);
    }
    return ssagaetingPage(app);
  },
  test: () => testHubPage(app),
  'love-test': ([p]) => loveTestPage(app, p === 'GIVE' ? 'GIVE' : 'RECEIVE'),
  'love-result': () => loveResultPage(app),
  values: () => valuesPage(app),
  'value-stats': () => valueStatsPage(app),
  manual: () => manualPage(app),
  archive: () => archivePage(app),
  type: ([code]) => typePage(app, code),
  daily: ([number]) => dailyPage(app, number),
  balance: () => balancePage(app),
  play: args => playPage(app, args),
  lovetest: ([id]) => lovetestPage(app, id),
  feed: async ([sub]) => {
    const view = app;
    const couple = (await journey()).relation === 'COUPLE';
    if (view !== app) return undefined;
    if (sub === 'friends') return showCommunity(view, feedTabs(sub, couple), 'friends', 'finder');
    if (couple) return location.replace('#feed/friends'); // 커플은 연애 추천에 참여하지 않는다
    return sub === 'map' ? mapPage(view) : feedPage(view);
  },
  matches: () => matchesPage(app),
  sent: () => sentPage(app),
  match: ([id]) => matchPage(app, id),
  report: ([id]) => compatPage(app, id),
  join: () => joinPage(app),
  me: async ([sub]) => {
    const view = app;
    const couple = (await journey()).relation === 'COUPLE';
    if (view !== app) return undefined;
    if (couple && ['ideal', 'top5', 'dealbreakers'].includes(sub)) return location.replace('#me'); // 커플은 이상형을 적지 않는다
    return ({
      profile: () => profilePage(app),
      friends: () => showCommunity(app, head('', '친구 프로필', '<a href="#me">마이페이지로</a>'), 'friends', 'profile'),
      traits: () => traitsPage(app),
      ideal: () => idealPage(app),
      top5: () => top5Page(app),
      dealbreakers: () => dealbreakersPage(app),
    })[sub]?.() ?? mePage(app, signedOut);
  },
};

async function render() {
  closeModal();
  freshApp();
  const view = app;
  view.innerHTML = loading(); // 회원 상태를 확인하는 동안에도 빈 화면이 보이지 않게
  await leaveCommunity();
  if (view !== app) return; // 기다리는 사이 다른 메뉴로 옮겼다
  const [page, ...args] = (location.hash.slice(1) || 'home').split('/');
  const nav = $('#siteNav');
  const profile = $('header .profile');
  if (page === 'privacy') {
    if (!tokens.get()) {
      nav.innerHTML = '';
      profile.hidden = true;
    }
    privacyPage(app); // 로그인 전에도 볼 수 있다
    return;
  }
  if (!tokens.get()) {
    nav.innerHTML = '';
    profile.hidden = true;
    if (page !== 'login') {
      if (loginFirst.get()) location.replace('#login'); // 방금 로그아웃한 탭에서는 20문답을 다시 권하지 않는다
      else await guestPage(view);
      return;
    }
    await loginPage(app, async () => {
      clearDrafts({ keepGuest: true });
      claimGuest();
      forgetJourney();
      try {
        const j = await journey(true);
        carryOver(j.test_done);
        const next = journeyDone(j) && !claimedAnswers() ? 'home' : 'start';
        if (location.hash === '#'+next) {
          playScene();
          render();
        } else location.replace('#'+next);
      } catch (e) { view.innerHTML = failed(e); }
    }, {
      waiting: Boolean(guestAnswers()),
      onTest: () => { // 처음부터 답하기, 또는 풀던 문항으로 돌아가기
        if (guestAnswers()) dropGuest();
        loginFirst.set(false);
        location.hash = 'home';
      },
    });
    return;
  }
  if (page === 'login') {
    location.replace('#home');
    return;
  }
  dropStrangers();
  try {
    if (page !== 'start' && (!journeyDone(await journey()) || claimedAnswers() || resultUnseen.get())) {
      location.replace('#start'); // 가입한 뒤에는 처음 안내부터, 날이 바뀌면 오늘의 밸런스 게임부터
      return;
    }
  } catch (e) {
    view.innerHTML = failed(e);
    return;
  }
  if (view !== app) return;
  const active = SECTION[page] ?? page;
  nav.innerHTML = NAV.map(([key, label]) =>
    `<a href="#${key}"${active === key ? ' class="on" aria-current="page"' : ''}><span>${label}</span></a>`,
  ).join('');
  profile.hidden = false;
  profile.classList.toggle('on', active === 'me');
  try {
    await (ROUTES[page] ?? ROUTES.home)(args);
  } catch (e) {
    view.innerHTML = failed(e);
  }
  if (page !== 'start' && view === app && knownJourney()) refreshNews(knownJourney().relation === 'COUPLE');
}

$('#close').onclick = closeModal;
watchLoading();
startMotion(page => SECTION[page] ?? page);
bindChips(document);
addEventListener('hashchange', () => {
  render();
  scrollTo(0, 0);
});
render();
setInterval(() => {
  if (!document.hidden && tokens.get() && !document.querySelector('.gate-stage')) {
    journey()
      .then(j => refreshNews(j.relation === 'COUPLE'))
      .catch(() => {});
  }
}, 30000);
// 같은 탭에서 입장을 마치면 다음에는 바로 웹을 표시하고, 하단 링크에서 다시 볼 수 있다.
const openedBoardDetails = /^#board\/(comments|posts)(?:\/|$)/.test(location.hash);
if (!introSeen() && !(openedBoardDetails && tokens.get())) playIntro();
$('#replayIntro')?.addEventListener('click', e => {
  e.preventDefault();
  playIntro({ replay: true });
});
