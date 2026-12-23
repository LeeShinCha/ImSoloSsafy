// 처음 안내.
// 이메일 인증을 마친 새 회원(entryPage): 유형 테스트 20문항 → 입주 신청서 1~6단계 → 가입.
// 로그인한 회원(startPage): 20문항이 없으면 먼저 풀고, 현재 상태를 아직 안 골랐거나 다시 고를 때 그 단계만 보여 준다.
// 커플·그냥 둘러보기는 광장으로, 솔로는 매칭 준비로 간다. 오늘의 밸런스 게임은 여기에서 묻지 않는다.
import { api, errorText, tokens } from './api.js';
import { basicsOf, openPaper, palace, runApplication } from './application.js';
import { claimedAnswers, claimGuest, dropGuest, expirePass, guestAnswers, guestStarted, paperDraft, resultUnseen, signupPass } from './guest.js';
import { talker, talkHtml } from './talk.js';
import { loveResultCard, runLoveTest } from './tests.js';
import { closeModal, modal, toast } from './ui.js';

let known = null; // 이 탭에서 이미 안내를 끝낸 계정이면 다시 묻지 않는다
export const forgetJourney = () => {
  known = null;
};
export async function journey(fresh = false) {
  if (fresh || !known) {
    const [love, relation] = await Promise.all([
      api.get('/assessments/love-language/me'),
      api.get('/me/relationship'), // 구현점 2와 함께 쓰는 연애 상태. 고르지 않았으면 LATER(둘러보기)
    ]);
    known = { test_done: love.some(r => r.perspective === 'RECEIVE'), relation: relation.status };
  }
  return known;
}
/** 이미 받아 둔 진행 상태 (없으면 null) */
export const knownJourney = () => known;
export const journeyDone = j => j.test_done && !joining.get();

// 가입하고 처음 안내를 받는 중이라는 표시. 새로 고쳐도 남은 질문을 이어서 한다.
const joining = {
  get: () => {
    try {
      return sessionStorage.getItem('solossafy.joining') === '1';
    } catch {
      return false; // 저장소가 꺼져 있으면 상태를 묻지 않고 둘러보기로 시작한다
    }
  },
  set: on => {
    try {
      if (on) sessionStorage.setItem('solossafy.joining', '1');
      else sessionStorage.removeItem('solossafy.joining');
    } catch {
      // 위와 같다
    }
  },
};
export const stopJoining = () => joining.set(false);

const PLACE = { SOLO: 'join', COUPLE: 'home', LATER: 'home' };
const go = hash => {
  stopJoining();
  forgetJourney();
  location.hash = hash;
};

const TEST_LINE = ['20문항으로 나의 연애 유형을 알아봐요. 더 마음이 가는 쪽을 골라 주세요.', ['테스트하러 가기'], '연애 유형 테스트'];

/** 유형 테스트 화면. 왼쪽에 궁궐, 오른쪽에 안내와 문항이 있다. 오른쪽 위 버튼(out)은 나가기 또는 로그아웃이다. */
function openStage(app, out, onOut) {
  app.innerHTML = `<section class="gate-stage" aria-label="연애 유형 테스트">
    <div class="journey-art">${palace}</div>
    <div class="journey-side">
      <div class="intro-theme"><button type="button" id="stageOut">${out}</button></div>
      <div class="journey-content"><div class="stage-work" hidden></div>${talkHtml}</div>
    </div></section>`;
  const stage = app.querySelector('.gate-stage');
  const work = stage.querySelector('.stage-work');
  const talk = talker(stage, true);
  stage.querySelector('#stageOut').onclick = onOut;
  const alive = () => stage.isConnected;

  const say = async (line, options, step) => {
    work.hidden = true;
    talk.panel.hidden = false;
    const choice = await talk.ask(line, options, step);
    return alive() ? choice : new Promise(() => {}); // 화면을 떠났으면 이어 가지 않는다
  };
  /** 안내 자리에 테스트를 띄운다. 끝내면 true, 첫 문항에서 뒤로 가면 false. */
  const test = run =>
    new Promise((done, fail) => {
      talk.panel.hidden = true;
      work.hidden = false;
      run(work, { onDone: () => alive() && done(true), onExit: () => alive() && done(false) }).catch(fail);
    });
  return { alive, say, test };
}

/** 가입한 사람이 고른 현재 상태를 저장하고, 고른 곳으로 보낸다. */
async function settle(picked) {
  await api.post('/me/relationship', { status: picked });
  if (picked === 'COUPLE') await api.post('/me/matching/leave'); // 커플은 다른 사람의 연애 추천에도 나오지 않는다
  go(PLACE[picked]);
}

/** 가입하기 전에 푼 20문답을 낸다. 실패하면 답을 그대로 두고 다시 시도한다. */
async function sendAnswers(answers) {
  try {
    await api.post('/assessments/love-language', { perspective: 'RECEIVE', answers });
    resultUnseen.set(true);
  } catch (e) {
    if (e.status !== 422) throw e;
    toast('그사이 문항이 바뀌어서 다시 풀어야 해요.');
  }
  dropGuest();
}

/** 이메일 인증을 마친 새 회원: 20문답을 풀고 신청서를 쓰면 가입한다. 적은 것은 모두 이 탭에만 있다. */
export async function entryPage(app, { onExpired, onLeave }) {
  const test = async () => {
    const { alive, say, test } = openStage(app, '나가기', onLeave);
    try {
      if (!guestStarted()) await say(...TEST_LINE); // 풀던 중이면 안내를 건너뛰고 이어서 푼다
      while (!(await test((root, on) => runLoveTest(root, 'RECEIVE', { ...on, guest: true })))) await say(...TEST_LINE);
      apply();
    } catch (e) {
      if (!alive()) return;
      await say(errorText(e), ['다시 시도']);
      entryPage(app, { onExpired, onLeave });
    }
  };
  const join = async (values, picked) => {
    const { email, code, gender } = signupPass.get();
    const signup = { ...basicsOf(values), gender, terms_agreed: true, privacy_agreed: true, community_policy_agreed: true };
    let pair;
    try {
      pair = await api.post('/auth/verify', { email, code, signup }, { auth: false });
    } catch (e) {
      if (e.code !== 'OTP_INVALID') throw e;
      expirePass();
      onExpired();
      return;
    }
    tokens.set(pair);
    joining.set(true);
    claimGuest();
    try {
      await sendAnswers(claimedAnswers());
      if ((await journey(true)).test_done) {
        await settle(picked);
        return;
      }
    } catch {
      // 가입은 됐으므로 남은 것은 로그인한 회원의 안내에서 이어서 한다
    }
    location.hash = 'start';
  };
  const apply = () => {
    const { values = {}, step = 0 } = paperDraft.get() ?? {};
    runApplication(openPaper(app, '나가기', onLeave), {
      values,
      step,
      onSave: (v, n) => paperDraft.set({ values: v, step: n }),
      onExit: test,
      onPick: picked => join(values, picked),
    });
  };
  if (guestAnswers()) apply();
  else await test();
}

export async function startPage(app, sub, onSignedOut) {
  let stage;
  try {
    let j = await journey(true);
    const answers = claimedAnswers();
    if (answers) {
      await sendAnswers(answers);
      j = await journey(true);
    }
    if (!app.isConnected) return;
    if (!j.test_done) {
      joining.set(true);
      stage = openStage(app, '로그아웃', onSignedOut);
      while (!j.test_done) {
        await stage.say(...TEST_LINE);
        if (await stage.test((root, on) => runLoveTest(root, 'RECEIVE', on))) resultUnseen.set(true);
        j = await journey(true);
      }
      if (!stage.alive()) return;
    }
    if (!joining.get() && sub !== 'relation') {
      go('home');
      return;
    }
    const again = !joining.get(); // 마이페이지에서 다시 고르러 왔다
    runApplication(openPaper(app, '로그아웃', onSignedOut), {
      relationOnly: true,
      onExit: again ? () => go('me') : undefined,
      onPick: settle,
    });
  } catch (e) {
    if (!app.isConnected || !tokens.get()) return; // 로그인이 풀리면 main.js가 로그인 화면을 띄운다
    stage ??= openStage(app, '로그아웃', onSignedOut);
    await stage.say(errorText(e), ['다시 시도']);
    startPage(app, sub, onSignedOut);
  }
}

/** 가입하면서 낸 20문답의 결과를 도착한 화면 위에 한 번 보여 준다. */
export async function showResult(next) {
  const main = (await api.get('/assessments/love-language/me')).find(r => r.perspective === 'RECEIVE');
  resultUnseen.set(false);
  if (!main) return;
  modal(loveResultCard(main, next));
  document.querySelector('#resultNext').onclick = closeModal;
}
