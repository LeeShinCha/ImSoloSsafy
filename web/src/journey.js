// 처음 안내. 로그인 전(guestPage): 유형 테스트 20문항 → 가입 화면.
// 가입한 뒤(startPage): 결과 → 문지기 안내 → 오늘의 밸런스 게임 3개 → 솔로/커플/둘러보기
// → 가치관 테스트 권유 → 가치관 테스트 또는 고른 화면. 20문항 없이 가입했으면 여기에서 먼저 푼다.
// 기존 회원: 그날 처음 들어올 때 오늘의 밸런스 게임 3개를 고르면 바로 광장으로 간다.
import { api, errorText, tokens } from './api.js';
import { carryOver, claimedAnswers, dropGuest, guestStarted, resultUnseen } from './guest.js';
import { guardHtml, talker, talkHtml } from './talk.js';
import { loveResultCard, runLoveTest } from './tests.js';
import { themeAmbient, themeImage } from './theme.js';
import { esc } from './ui.js';

let known = null; // 이 탭에서 이미 안내를 끝낸 계정이면 다시 묻지 않는다
let knownDay = '';
const today = () => new Date().toLocaleDateString('sv', { timeZone: 'Asia/Seoul' }); // 밸런스 게임이 바뀌는 날짜
export const forgetJourney = () => {
  known = null;
};
export async function journey(fresh = false) {
  const day = today();
  if (fresh || !known || knownDay !== day) {
    const [love, games, relation] = await Promise.all([
      api.get('/assessments/love-language/me'),
      api.get('/balance-games/today'),
      api.get('/me/relationship'), // 구현점 2와 함께 쓰는 연애 상태. 고르지 않았으면 LATER(둘러보기)
    ]);
    known = {
      test_done: love.some(r => r.perspective === 'RECEIVE'),
      balance_done: games.every(g => g.answered_today),
      relation: relation.status,
    };
    knownDay = day;
  }
  return known;
}
/** 이미 받아 둔 진행 상태 (없으면 null) */
export const knownJourney = () => known;
export const journeyDone = j => j.test_done && j.balance_done && !joining.get();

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

const PLACE = { SOLO: 'feed', COUPLE: 'camp', LATER: 'camp' };
const go = hash => {
  stopJoining();
  forgetJourney();
  location.hash = hash;
};

const TEST_LINE = ['먼저 연애 유형을 알아볼게요. 20문항이고, 더 마음이 가는 쪽을 고르면 돼요.', ['테스트하러 가기'], '유형 테스트'];

/** 문지기가 서 있는 화면. 오른쪽 위 버튼(out)은 로그인 전에는 로그인, 뒤에는 로그아웃이다. */
function openStage(app, out, onOut) {
  app.innerHTML = `<section class="intro gate-stage" data-phase="dialogue" aria-label="문지기 안내">
    <div class="intro-landscape" aria-hidden="true">${themeImage('interior', 'class="intro-exterior"')}</div>${themeAmbient()}
    <div class="intro-theme"><button type="button" id="stageOut">${out}</button></div>
    ${guardHtml()}<div class="guard-near" aria-hidden="true">${themeImage('guard')}</div><div class="stage-note"></div><div class="stage-work" hidden></div>${talkHtml}</section>`;
  const stage = app.querySelector('.gate-stage');
  const work = stage.querySelector('.stage-work');
  const note = stage.querySelector('.stage-note');
  const talk = talker(stage, true);
  stage.querySelector('#stageOut').onclick = onOut;
  const alive = () => stage.isConnected;

  const say = async (line, options, step, mode = 'talk') => {
    stage.dataset.mode = mode;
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
      talk.panel.hidden = true;
      work.hidden = false;
      run(work, { onDone: () => alive() && done(true), onExit: () => alive() && done(false) }).catch(fail);
    });
  /** 문지기를 비키게 하고 가운데에 상자를 띄운다. 누른 버튼을 돌려준다. */
  const card = (html, focus = 'button') =>
    new Promise(done => {
      stage.dataset.mode = 'work';
      note.innerHTML = '';
      talk.panel.hidden = true;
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
  return { stage, work, note, talk, alive, say, test, card };
}

/** 로그인 전: 유형 테스트 20문항을 먼저 풀고 가입 화면으로 간다. 답은 이 탭에만 있다. */
export async function guestPage(app) {
  const toLogin = () => {
    location.hash = 'login';
  };
  const { alive, say, test } = openStage(app, '이미 회원이에요', toLogin);
  try {
    if (!guestStarted()) await say(...TEST_LINE); // 풀던 중이면 안내를 건너뛰고 이어서 푼다
    while (!(await test((root, on) => runLoveTest(root, 'RECEIVE', { ...on, guest: true })))) await say(...TEST_LINE);
    toLogin();
  } catch (e) {
    if (!alive()) return;
    if ((await say(errorText(e), ['다시 시도', '가입부터 하기'])) === 1) toLogin();
    else guestPage(app);
  }
}

export async function startPage(app, sub, onSignedOut) {
  const { stage, work, note, talk, alive, say, test, card } = openStage(app, '로그아웃', onSignedOut);

  /** 문지기가 상반신이 크게 보이게 앞으로 걸어온다. 안내를 마칠 때까지 가운데에 서 있다. */
  const approach = async () => {
    stage.dataset.mode = 'near';
    note.innerHTML = '';
    talk.panel.hidden = true;
    work.hidden = true;
    const near = stage.querySelector('.guard-near');
    const picture = near.querySelector('img');
    await picture.decode().catch(() => {});
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || !alive()) return;
    const walk = near.animate([{ scale: 0.56, opacity: 0 }, { opacity: 1, offset: 0.16 }, { scale: 1, opacity: 1 }], { duration: 2100, easing: 'cubic-bezier(.3, .1, .4, 1)' });
    const steps = picture.animate([{ translate: '-3px 7px' }, { translate: '0 14px' }, { translate: '3px 5px' }, { translate: '0 14px' }, { translate: '-3px 7px' }], {
      duration: 700,
      iterations: 3,
      easing: 'ease-in-out',
    });
    await Promise.all([walk.finished, steps.finished]).catch(() => {});
  };

  /** 가운데에 밸런스 게임 한 문항을 띄우고 고른 보기를 돌려준다. */
  const versus = (game, step) =>
    new Promise(done => {
      stage.dataset.mode = 'work';
      talk.panel.hidden = true;
      work.hidden = false;
      work.innerHTML = `<div class="box question versus enter-next"><small>${step}</small><h2>${esc(game.body)}</h2>
        <div class="versus-choices">${game.options.map((o, i) => `<button type="button" data-pick="${i}">${esc(o.label)}</button>`).join('<span aria-hidden="true">VS</span>')}</div></div>`;
      work.querySelectorAll('[data-pick]').forEach(b => {
        b.onclick = () => {
          work.querySelectorAll('button').forEach(x => {
            x.disabled = true;
          });
          done(game.options[Number(b.dataset.pick)]);
        };
      });
      work.querySelector('button').focus({ preventScroll: true });
    });

  /** 오늘의 밸런스 게임. 그날은 모두 같은 문항이고, 다 골라야 넘어간다. 새로 고치면 남은 것부터 묻는다. */
  const balance = async () => {
    const games = await api.get('/balance-games/today');
    await approach();
    if (!alive()) return;
    await say(`${joining.get() ? '유형 테스트를 마쳤네요!' : '오늘도 와 줘서 반가워요!'} 이쪽에서 오늘의 밸런스 게임에 참여해 보세요.`, ['참여하기'], '오늘의 밸런스 게임', 'near');
    for (const [i, game] of games.entries()) {
      if (game.answered_today) continue;
      const pick = await versus(game, `오늘의 밸런스 게임 ${i + 1} / ${games.length}`);
      const { choice_counts: counts } = await api.post('/balance-games/answer', { question_id: game.id, choice: pick.index });
      const total = Object.values(counts ?? {}).reduce((sum, n) => sum + n, 0);
      note.innerHTML = `<small>내 선택</small><strong>${esc(pick.label)}</strong>${
        total ? `<small>${Math.round((100 * (counts[pick.index] ?? 0)) / total)}%가 같은 답을 골랐어요.</small>` : ''
      }`;
    }
  };

  /** 로그인 전에 푼 답을 낸다. 이미 저장된 결과가 있으면 물어보고 바꾼다. 실패하면 답을 그대로 두고 다시 시도한다. */
  const sendGuest = async (answers, testDone) => {
    if (testDone) {
      const pick = await card(`<div class="box question"><small>내 20문답</small><h2>저장해 둔 결과가 있어요</h2>
        <p>방금 답한 20문답으로 바꿀까요? 바꾸면 전에 저장한 결과는 사라져요.</p>
        <div class="answer-list"><button type="button" data-keep>저장한 결과 그대로 두기</button><button type="button" data-replace>방금 답한 결과로 바꾸기</button></div></div>`);
      if (pick.dataset.keep !== undefined) {
        dropGuest();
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
    if (main && alive()) await card(loveResultCard(main, j.balance_done ? '다음으로' : '오늘의 밸런스 게임 하러 가기'), 'h2');
    resultUnseen.set(false);
  };

  const flow = async () => {
    let j = await journey(true);
    if (!j.test_done) joining.set(true);
    const answers = claimedAnswers();
    if (answers) {
      await sendGuest(answers, j.test_done);
      j = await journey(true);
    } else carryOver(j.test_done);
    while (!j.test_done) {
      await say(...TEST_LINE);
      if (await test((root, on) => runLoveTest(root, 'RECEIVE', on))) resultUnseen.set(true);
      j = await journey(true);
    }
    if (resultUnseen.get()) await result(j);
    if (!j.balance_done) {
      await balance();
      j = await journey(true);
    }
    if (!joining.get() && sub !== 'relation') {
      go('home');
      return;
    }
    const picked = ['SOLO', 'COUPLE', 'LATER'][await say('지금 어떤 마음으로 오셨어요?', ['솔로', '커플', '그냥 둘러보기'], '현재 상태')];
    await api.post('/me/relationship', { status: picked });
    if (picked === 'COUPLE') await api.post('/me/matching/leave'); // 커플은 다른 사람의 연애 추천에도 나오지 않는다
    note.innerHTML = '';
    if (sub === 'relation') {
      go(PLACE[picked]);
      return;
    }
    const next = await say(
      picked === 'COUPLE'
        ? '가치관 테스트를 하면 나를 더 잘 알 수 있어요. 지금 해 볼까요?'
        : '가치관 테스트를 하고 프로필을 작성하면 매칭률이 올라가요. 지금 해 볼까요?',
      ['가치관 테스트 하러가기', '일단 둘러보기'],
      '가치관 테스트',
    );
    go(next === 0 ? 'values' : PLACE[picked]);
  };

  try {
    await flow();
  } catch (e) {
    if (!alive()) return;
    if (!tokens.get()) return; // 로그인이 풀리면 main.js가 로그인 화면을 띄운다
    await say(errorText(e), ['다시 시도']);
    startPage(app, sub, onSignedOut);
  }
}
