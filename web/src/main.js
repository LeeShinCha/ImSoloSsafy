import { clearDrafts } from './drafts.js';
// 나는 쏠로싸피 웹. 인트로 → 유형 테스트 20문항 → 가입 → 프로필 → 결과 → 상태별 이동. 앱과 같은 서버 API를 쓴다.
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
import './selection.css';
import './village.css';
import { api, setOnAuthLost, tokens } from './api.js';
import { loginPage } from './auth.js';
import { dailyBoardPage, dailyCommentsPage, dailyHistoryPage } from './board.js';
import { ssagaetingPage } from './ssagaeting.js';
import { privacyPage } from './privacy.js';
import { claimedAnswers, claimGuest, dropGuest, dropStrangers, guestAnswers, joining, profilePending, leaveGuest, resultUnseen } from './guest.js';
import { introSeen, playIntro, resetIntro } from './intro.js';
import { forgetJourney, guestPage, journey, knownJourney, startPage, stopJoining } from './journey.js';
import { mapPage } from './map.js';
import { archivePage, balancePage, dailyPage, homePage, typePage } from './home.js';
import { playPage } from './plays.js';
import { lovetestPage } from './lovetests.js';
import { leaveCommunity, showCommunity } from './community.js';
import { refreshNews } from './news.js';
import { compatPage, feedPage, coupleMatchingPage, matchesPage, matchPage, sentPage } from './people.js';
import { idealPage, joinPage, missingMatchSections, mePage, settingsPage, profilePage, top5Page, traitsPage } from './me.js';
import { loveResultPage, loveTestPage, manualPage, testHubPage, valuesPage, valueStatsPage } from './tests.js';
import { $, bindChips, closeModal, failed, head, loading, returnFromEditor } from './ui.js';
import { watchLoading } from './palace-loading.js';
import { startMotion } from './motion.js';

let app = $('#app');
/** 화면을 옮길 때마다 새 영역을 쓴다. 이전 화면이 늦게 받은 내용은 떼어 낸 영역에만 그려져 새 화면을 덮지 않는다. */
function freshApp() {
  const next = app.cloneNode(false);
  app.replaceWith(next);
  app = next;
}
const NAV = [
  ['home', '메인페이지', '⌂'],
  ['camp', '연애숙려캠프', '⚖'],
  ['feed', '매칭', '♡'],
  ['friends', '싸개팅', '♧'],
  ['board', '게시판', '✎'],
];
// 메뉴 강조: 하위 화면이 어느 메뉴에 속하는지
const SECTION = {
  archive: 'home',
  type: 'home',
  daily: 'home',
  balance: 'home',
  play: 'home',
  lovetest: 'home',
  matches: 'feed',
  match: 'feed',
  sent: 'feed',
  report: 'feed',
  ssagaeting: 'friends',
  test: 'me',
  'love-test': 'me',
  'love-result': 'me',
  values: 'me',
  'value-stats': 'me',
  manual: 'me',
  join: 'feed',
  me: 'me',
};

const signedOut = () => {
  leaveGuest();
  stopJoining();
  forgetJourney();
  resetIntro();
  history.replaceState(null, '', '#home');
  render();
};
setOnAuthLost(signedOut);
const signOut = async () => {
  const pair = tokens.get();
  if (pair) await api.post('/auth/logout', { refresh: pair.refresh }).catch(() => {});
  tokens.clear();
  signedOut();
};

// 싸개팅. 메뉴 주소는 #friends이고, 화면 안의 링크는 #ssagaeting/… 을 쓴다
const ssagaeting = ([sub]) => {
  if (sub === 'friends') return showCommunity(app, '', 'friends', 'finder');
  const titles = { blind: '5대5 블라인드 소개팅', intro: '친구 소개하기' };
  if (Object.hasOwn(titles, sub)) {
    const back = '<a href="#ssagaeting">싸개팅으로 돌아가기</a>';
    return showCommunity(app, head('싸개팅', titles[sub], back), 'friends', sub);
  }
  return ssagaetingPage(app);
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
    return dailyBoardPage(app);
  },
  test: () => testHubPage(app),
  'love-test': ([p]) => loveTestPage(app, p === 'GIVE' ? 'GIVE' : 'RECEIVE'),
  'love-result': () => loveResultPage(app),
  values: ([source]) => valuesPage(app, source === 'join'),
  'value-stats': () => valueStatsPage(app),
  manual: () => manualPage(app),
  archive: () => archivePage(app),
  type: ([code]) => typePage(app, code),
  daily: ([number]) => dailyPage(app, number),
  balance: () => balancePage(app),
  play: args => playPage(app, args),
  lovetest: ([id]) => lovetestPage(app, id),
  settings: () => settingsPage(app, signedOut),
  friends: ssagaeting,
  ssagaeting,
  feed: async ([sub]) => {
    const view = app;
    const couple = (await journey()).relation === 'COUPLE';
    if (view !== app) return undefined;
    if (sub === 'friends') return location.replace('#friends');
    if (couple) return coupleMatchingPage(view);
    const settings = await api.get('/me/match-settings');
    if (!view.isConnected) return;
    if (settings.mode !== 'MATCHING' || missingMatchSections(settings).length) return joinPage(view, false, settings);
    return sub === 'map' ? mapPage(view) : feedPage(view);
  },
  matches: () => matchesPage(app),
  sent: () => sentPage(app),
  match: ([id]) => matchPage(app, id),
  report: ([id]) => compatPage(app, id),
  join: ([step]) => joinPage(app, step === 'confirm'),
  me: async ([sub, source]) => {
    const view = app;
    const couple = (await journey()).relation === 'COUPLE';
    if (view !== app) return undefined;
    if (sub === 'dealbreakers') return location.replace('#values');
    if (couple && ['ideal', 'top5'].includes(sub)) return location.replace('#me'); // 커플은 이상형을 적지 않는다
    return ({
      profile: () => profilePage(app),
      traits: () => traitsPage(app, source === 'join'),
      ideal: () => idealPage(app, source === 'join'),
      top5: () => top5Page(app),
    })[sub]?.() ?? mePage(app);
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
  const tools = document.querySelectorAll('.site-tools a');
  const hideTools = () => tools.forEach(link => { link.hidden = true; });
  if (page === 'privacy') {
    if (!tokens.get()) {
      nav.innerHTML = '';
      hideTools();
    }
    privacyPage(app); // 로그인 전에도 볼 수 있다
    return;
  }
  if (!tokens.get()) {
    nav.innerHTML = '';
    hideTools();
    // 로그인 주소가 이전 방문에서 남아 있어도 두 번의 대화와 영상을 먼저 진행한다.
    const memberLogin = page === 'login' && args[0] === 'member';
    const waiting = !memberLogin && Boolean(guestAnswers());
    if (!introSeen() || (page === 'login' && !waiting && !memberLogin)) {
      history.replaceState(null, '', '#home');
      view.replaceChildren();
      playIntro(render);
      return;
    }
    if (page !== 'login') {
      await guestPage(view);
      return;
    }
    await loginPage(view, async (signedUp, stage) => {
      clearDrafts({ keepGuest: true });
      if (signedUp || waiting) claimGuest();
      else dropGuest();
      resultUnseen.set(false);
      joining.set(signedUp);
      profilePending.set(signedUp);
      forgetJourney();
      try {
        if (signedUp && stage) {
          // 가입 API는 반까지 받으면 완료된다. 같은 신청서 위에서 6~10번을 이어서 받는다.
          history.replaceState(null, '', '#start');
          view.querySelector('.login')?.remove();
          await startPage(view, undefined, signOut, stage);
          return;
        }
        // 이미 가입한 회원은 이전에 테스트나 프로필을 끝내지 않았어도 바로 입장한다.
        const next = signedUp || claimedAnswers() ? 'start' : 'home';
        location.replace('#' + next);
      } catch (e) { view.innerHTML = failed(e); }
    }, {
      waiting,
      onTest: () => { // 처음부터 답하기, 또는 풀던 문항으로 돌아가기
        if (guestAnswers()) dropGuest();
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
    const state = await journey();
    if (view !== app) return;
    if (state.relation === 'COUPLE' && ['join', 'matches', 'sent'].includes(page)) return location.replace('#feed');
    if (page !== 'start' && (joining.get() || claimedAnswers() || resultUnseen.get())) {
      location.replace('#start'); // 신규 가입 안내를 끝낸 뒤 요청한 화면으로 이동
      return;
    }
  } catch (e) {
    view.innerHTML = failed(e);
    return;
  }
  if (view !== app) return;
  const editingForJoin = (page === 'me' || page === 'values') && args.at(-1) === 'join';
  const active = page === 'start' ? undefined : editingForJoin ? 'feed' : SECTION[page] ?? page;
  nav.innerHTML = NAV.map(([key, label, icon]) =>
    `<a href="#${key}"${active === key.split('/')[0] ? ' class="on" aria-current="page"' : ''}><span class="nav-icon" aria-hidden="true">${icon}</span><span>${label}</span></a>`,
  ).join('');
  tools.forEach(link => {
    link.hidden = false;
    const on = link.hash === '#' + active;
    link.classList.toggle('on', on);
    if (on) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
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
const editorRoute = /^#(?:me\/(?:traits|ideal)|values)(?:\/join)?$/;
document.addEventListener('click', e => {
  if (!editorRoute.test(location.hash) || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
  const fromJoin = location.hash.endsWith('/join');
  const link = e.target.closest('#app .sectionhead a');
  if (link?.hash !== (fromJoin ? '#join' : '#me')) return;
  e.preventDefault();
  returnFromEditor(fromJoin);
});
addEventListener('hashchange', event => {
  const hash = new URL(event.newURL).hash;
  const parent = hash.endsWith('/join') ? '#join' : '#me';
  if (editorRoute.test(hash) && new URL(event.oldURL).hash === parent && location.hash === hash) {
    history.replaceState({ ...history.state, editorParent: parent }, '');
  }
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
$('#replayIntro')?.addEventListener('click', e => {
  e.preventDefault();
  playIntro();
});
