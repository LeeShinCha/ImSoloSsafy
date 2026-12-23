// 처음 안내. 로그인 전(guestPage): 유형 테스트 20문항 → 가입 화면.
// 가입한 뒤 프로필 → 캐릭터 결과. 솔로는 프로필 추가 또는 메인, 커플은 메인으로 간다.
import { api, errorText, tokens } from './api.js';
import { claimedAnswers, dropGuest, hasGuestDraft, joining, profilePending, resultUnseen } from './guest.js';
import { guardHtml, talker, talkHtml } from './talk.js';
import { loveResultCard, runLoveTest } from './tests.js';
import { themeImage } from './theme.js';
import { welcomeProfile } from './welcome-profile.js';

let known = null; // 이 탭에서 이미 안내를 끝낸 계정이면 다시 묻지 않는다
export const forgetJourney = () => {
  known = null;
};
export async function journey(fresh = false) {
  if (fresh || !known) {
    const [love, relation] = await Promise.all([
      api.get('/assessments/love-language/me'),
      api.get('/me/relationship'),
    ]);
    known = {
      test_done: love.some(r => r.perspective === 'RECEIVE'),
      relation: relation.status,
    };
  }
  return known;
}
/** 이미 받아 둔 진행 상태 (없으면 null) */
export const knownJourney = () => known;

export const stopJoining = () => joining.set(false);

const go = hash => {
  stopJoining();
  forgetJourney();
  location.hash = hash;
};

const TEST_LINE = ['애정촌에서 나는 어떤 캐릭터일까요? 20문답으로 알아봐요.', ['20문답 시작하기'], '연애 유형 테스트', 'invite'];

/** 신청서와 테스트가 공유하는 배경. 문지기는 실제 대사가 있을 때만 추가한다. */
export function createStage() {
  const stage = document.createElement('section');
  stage.className = 'intro gate-stage';
  stage.dataset.mode = 'work';
  stage.dataset.phase = 'dialogue';
  stage.setAttribute('aria-label', '애정촌 입장');
  stage.innerHTML = `<div class="intro-landscape" aria-hidden="true">${themeImage('interior', 'class="intro-exterior"')}</div>
    <div class="intro-theme" hidden><button type="button" id="stageOut"></button></div>
    <div class="stage-note"></div><div class="stage-work"></div>`;
  return stage;
}

function openStage(app, out, onOut, { stage = createStage(), memberInvite = false } = {}) {
  if (stage.parentElement !== app) app.replaceChildren(stage);
  const work = stage.querySelector('.stage-work');
  const note = stage.querySelector('.stage-note');
  const exit = stage.querySelector('#stageOut');
  exit.textContent = out;
  exit.onclick = onOut;
  exit.parentElement.hidden = !out;
  let talk;
  const alive = () => stage.isConnected;

  const say = async (line, options, step, mode = 'talk') => {
    if (!talk) {
      stage.insertAdjacentHTML('beforeend', guardHtml() + talkHtml);
      talk = talker(stage, true);
      if (memberInvite) {
        const stack = document.createElement('div');
        stack.className = 'member-invite';
        talk.panel.before(stack);
        stack.append(talk.panel, exit.parentElement);
      }
    }
    stage.dataset.mode = mode;
    stage.scrollTop = 0;
    work.hidden = true;
    talk.panel.hidden = false;
    const choice = await talk.ask(line, options, step);
    return alive() ? choice : new Promise(() => {}); // 화면을 떠났으면 이어 가지 않는다
  };
  /** 문지기를 비키게 하고 가운데에 테스트를 띄운다. 끝내면 true, 첫 문항에서 뒤로 가면 false. */
  const test = run =>
    new Promise((done, fail) => {
      stage.dataset.mode = 'work';
      note.innerHTML = '';
      if (talk) talk.panel.hidden = true;
      work.replaceChildren(); // 다시 시작할 때 새 문항을 기다리는 동안 이전 버튼이 눌리지 않게 한다.
      work.hidden = false;
      run(work, { onDone: () => alive() && done(true), onExit: () => alive() && done(false) }).catch(fail);
    });
  /** 문지기를 비키게 하고 가운데에 상자를 띄운다. 누른 버튼을 돌려준다. */
  const card = (html, focus = 'button') =>
    new Promise(done => {
      stage.dataset.mode = 'work';
      note.innerHTML = '';
      if (talk) talk.panel.hidden = true;
      work.hidden = false;
      work.innerHTML = html;
      stage.scrollTop = 0;
      work.onclick = e => {
        const button = e.target.closest('button');
        if (!button || !alive()) return;
        work.onclick = null;
        done(button);
      };
      work.querySelector(focus)?.focus({ preventScroll: true });
    });
  return { stage, work, note, alive, say, test, card };
}

/** 로그인 전: 유형 테스트 20문항을 먼저 풀고 가입 화면으로 간다. 답은 이 탭에만 있다. */
export async function guestPage(app, verified = false) {
  const memberLogin = () => { location.hash = 'login/member'; };
  const { stage, alive, say, test } = openStage(app, verified ? '' : '기존 회원이에요', memberLogin, { memberInvite: !verified });
  try {
    // 인트로 영상이 닫히면 이 안내가 보인다. 풀던 답을 다시 볼 때는 곧바로 문항을 연다.
    let invite = !hasGuestDraft();
    while (alive()) {
      if (invite) {
        stage.querySelector('.intro-theme').hidden = verified;
        await say(...TEST_LINE);
      }
      stage.querySelector('.intro-theme').hidden = true;
      if (await test((root, on) => runLoveTest(root, 'RECEIVE', { ...on, guest: true }))) break;
      invite = true;
    }
    if (alive() && !verified) location.hash = 'login';
  } catch (e) {
    if (!alive()) return;
    await say(errorText(e), ['다시 시도']);
    return guestPage(app, verified);
  }
}

export async function startPage(app, sub, onSignedOut, mountedStage) {
  const { stage, work, note, alive, say, test, card } = openStage(app, '로그아웃', onSignedOut, { stage: mountedStage });

  /** 로그인 전에 푼 답을 낸다. 이미 저장된 결과가 있으면 물어보고 바꾼다. 실패하면 답을 그대로 두고 다시 시도한다. */
  const sendGuest = async (answers, testDone) => {
    if (testDone) {
      const pick = await card(`<div class="box question"><small>내 20문답</small><h2>저장해 둔 결과가 있어요</h2>
        <p>방금 답한 20문답으로 바꿀까요? 바꾸면 전에 저장한 결과는 사라져요.</p>
        <div class="answer-list"><button type="button" data-keep>기존 결과 유지</button><button type="button" data-replace>새 결과로 변경</button></div></div>`);
      if (pick.dataset.keep !== undefined) {
        dropGuest();
        resultUnseen.set(true);
        return;
      }
    }
    try {
      await api.post('/assessments/love-language', { perspective: 'RECEIVE', answers });
      resultUnseen.set(true);
    } catch (e) {
      if (e.status !== 422) throw e;
      note.innerHTML = '<small>그사이 문항이 바뀌어서 이 답은 쓸 수 없어요.</small>';
    }
    dropGuest();
  };
  const result = async j => {
    const main = (await api.get('/assessments/love-language/me')).find(r => r.perspective === 'RECEIVE');
    const action = main && alive() ? await card(loveResultCard(main, j.relation === 'SOLO'), 'h2') : null;
    if (!alive()) return;
    resultUnseen.set(false);
    go(action?.id === 'addProfile' ? 'me' : 'home');
  };

  const flow = async () => {
    let j = await journey(true);
    if (!alive()) return;
    if (profilePending.get()) {
      stage.dataset.mode = 'work';
      work.hidden = false;
      stage.scrollTop = 0;
      await welcomeProfile(work, j.relation);
      if (!alive()) return;
      profilePending.set(false);
      j = await journey(true);
    }
    if (!alive()) return;
    const answers = claimedAnswers();
    if (answers) {
      await sendGuest(answers, j.test_done);
      j = await journey(true);
    }
    while (joining.get() && !j.test_done) {
      await say(...TEST_LINE);
      if (await test((root, on) => runLoveTest(root, 'RECEIVE', on))) resultUnseen.set(true);
      j = await journey(true);
    }
    if (!alive()) return;
    if (resultUnseen.get()) return result(j);
    if (sub === 'relation') {
      const picked = ['SOLO', 'COUPLE'][await say('현재 연애 상태를 골라 주세요.', ['솔로', '커플'], '현재 상태')];
      await api.post('/me/relationship', { status: picked });
      if (alive()) go('me');
      return;
    }
    go('home');
  };

  try {
    await flow();
  } catch (e) {
    if (!alive()) return;
    if (!tokens.get()) return; // 로그인이 풀리면 main.js가 첫 대화로 돌아간다
    await say(errorText(e), ['다시 시도']);
    startPage(app, sub, onSignedOut);
  }
}
