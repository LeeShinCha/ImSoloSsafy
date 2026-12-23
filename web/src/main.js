import { clearDrafts } from './drafts.js';
// 나는 쏠로싸피 웹. 시작 영상 → 이메일 인증 → 유형 테스트 20문항 → 입주 신청서 1~6단계 → 광장. 앱과 같은 서버 API를 쓴다.
import './style.css';
import './layout.css';
import './board.css';
import './ssagaeting.css';
import './flow.css';
import './start.css';
import './application.css';
import './map.css';
import './plays.css';
import './people.css';
import './loading.css';
import './motion.css';
import './lovetest/lovetest.css';
import { api, setOnAuthLost, tokens } from './api.js';
import { loginPage } from './auth.js';
import { dailyBoardPage, dailyCommentsPage, dailyHistoryPage } from './board.js';
import { ssagaetingPage } from './ssagaeting.js';
import { privacyPage } from './privacy.js';
import { claimedAnswers, dropGuest, dropStrangers, leaveGuest, passed, resultUnseen, signupPass } from './guest.js';
import { introSeen, playIntro } from './intro.js';
import { entryPage, forgetJourney, journey, journeyDone, knownJourney, showResult, startPage, stopJoining } from './journey.js';
import { mapPage } from './map.js';
import { archivePage, balancePage, dailyPage, homePage, typePage } from './home.js';
import { playPage } from './plays.js';
import { lovetestPage } from './lovetests.js';
import { leaveCommunity, showCommunity } from './community.js';
import { refreshNews } from './news.js';
import { compatPage, feedPage, feedTabs, matchesPage, matchPage, sentPage } from './people.js';
import { joinPage, remindOnJoinExit } from './join.js';
import { dealbreakersPage, idealPage, mePage, profilePage, top5Page, traitsPage } from './me.js';
import { loveResultPage, loveTestPage, manualPage, testHubPage, valuesPage, valueStatsPage } from './tests.js';
import { $, bindChips, closeModal, confirmBox, failed, flower, head, icon, loading } from './ui.js';
import { playScene, startMotion } from './motion.js';

let app = $('#app');
/** 화면을 옮길 때마다 새 영역을 쓴다. 이전 화면이 늦게 받은 내용은 떼어 낸 영역에만 그려져 새 화면을 덮지 않는다. */
function freshApp() {
  const next = app.cloneNode(false);
  app.replaceWith(next);
  app = next;
}
// [주소, 이름, 아이콘, 폰 아래 메뉴에서 쓰는 짧은 이름]
const NAV = [
  ['home', '광장', 'plaza'],
  ['feed', '추천', 'people'],
  ['ssagaeting', '싸개팅', 'table'],
  ['matches', '매칭', 'match'],
  ['board', '게시판', 'board'],
  ['camp', '연애숙려캠프', 'camp', '캠프'],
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
  camp: () => showCommunity(app, head('연애숙려캠프'), 'cases'),
  board: ([sub, intent]) => {
    if (sub === 'history') return dailyHistoryPage(app);
    if (sub === 'comments') return dailyCommentsPage(app);
    if (sub === 'posts') {
      const postId = /^\d+$/.test(intent ?? '') ? Number(intent) : undefined;
      const back = postId ? ['#board/posts', '게시글 목록'] : ['#board', '게시판으로'];
      return showCommunity(app, head(postId ? '게시글' : '익명 게시판', back), 'board', postId);
    }
    if (sub === 'ssagaeting') return location.replace(`#ssagaeting${intent ? '/' + intent : ''}`);
    return dailyBoardPage(app);
  },
  ssagaeting: ([sub]) => {
    if (sub === 'friends') return showCommunity(app, head('친구 찾기', ['#ssagaeting', '싸개팅으로 돌아가기']), 'friends', 'finder');
    const titles = { blind: '5대5 블라인드 소개팅', intro: '친구 소개하기' };
    if (Object.hasOwn(titles, sub)) {
      return showCommunity(app, head(titles[sub], ['#ssagaeting', '싸개팅으로 돌아가기']), 'friends', sub);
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
    return sub === 'map' ? mapPage(view) : feedPage(view, sub);
  },
  matches: () => matchesPage(app),
  sent: () => sentPage(app),
  match: ([id]) => matchPage(app, id),
  report: ([id]) => compatPage(app, id),
  join: ([step]) => joinPage(app, step),
  me: async ([sub]) => {
    const view = app;
    const couple = (await journey()).relation === 'COUPLE';
    if (view !== app) return undefined;
    if (couple && ['ideal', 'top5', 'dealbreakers'].includes(sub)) return location.replace('#me'); // 커플은 이상형을 적지 않는다
    return ({
      profile: () => profilePage(app),
      friends: () => showCommunity(app, head('친구 프로필', ['#me', '내 프로필']), 'friends', 'profile'),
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
    if (passed()) {
      if (page !== 'welcome') location.replace('#welcome'); // 인증을 마쳤으면 20문답과 신청서를 이어서 한다
      else {
        await entryPage(view, {
          onExpired: () => {
            location.hash = 'login';
          },
          onLeave: () => confirmBox('20문답과 입주 신청서에 적은 내용이 지워져요.', '나가기', signedOut),
        });
      }
      return;
    }
    if (page !== 'login') {
      location.replace('#login');
      return;
    }
    await loginPage(view, {
      onMember: () => {
        clearDrafts();
        dropGuest(); // 이미 회원이면 이 탭에서 풀던 가입 전 답은 쓰지 않는다
        forgetJourney();
        location.replace('#home');
      },
      onNew: pass => {
        signupPass.set(pass);
        location.hash = 'welcome';
      },
    });
    return;
  }
  if (page === 'login' || page === 'welcome') {
    location.replace('#home');
    return;
  }
  dropStrangers();
  try {
    if (page !== 'start' && (!journeyDone(await journey()) || claimedAnswers())) {
      location.replace('#start'); // 가입한 뒤 남은 안내가 있으면 그것부터
      return;
    }
  } catch (e) {
    view.innerHTML = failed(e);
    return;
  }
  if (view !== app) return;
  const active = SECTION[page] ?? page;
  nav.innerHTML = NAV.map(([key, label, mark, short = label]) =>
    `<a href="#${key}"${active === key ? ' class="on" aria-current="page"' : ''} aria-label="${label}">${icon(mark)}<span class="full">${label}</span><span class="short">${short}</span></a>`,
  ).join('');
  profile.hidden = false;
  profile.classList.toggle('on', active === 'me');
  try {
    await (ROUTES[page] ?? ROUTES.home)(args);
  } catch (e) {
    view.innerHTML = failed(e);
  }
  if (page === 'start' || view !== app) return;
  if (knownJourney()) refreshNews(knownJourney().relation === 'COUPLE');
  if (resultUnseen.get()) showResult(page === 'join' ? '매칭 준비하기' : '광장 둘러보기').catch(() => {}); // 못 불러오면 다음 화면에서 다시
}

$('#close').onclick = closeModal;
$('#close').innerHTML = icon('close');
$('.site-header .brand').insertAdjacentHTML('afterbegin', flower());
$('.site-header .profile').insertAdjacentHTML('afterbegin', icon('me'));
$('body > footer').firstChild.textContent = ''; // 이름은 위쪽 줄에 이미 있다
startMotion(page => SECTION[page] ?? page);
bindChips(document);
addEventListener('hashchange', () => {
  remindOnJoinExit(app);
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
  playIntro();
});
