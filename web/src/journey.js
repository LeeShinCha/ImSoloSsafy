// 처음 안내. 가입: 유형 테스트 20문항 → 문지기 안내 → 오늘의 밸런스 게임 3개 → 솔로/커플/둘러보기
// → 가치관 테스트 권유 → 가치관 테스트 또는 고른 화면.
// 기존 회원: 그날 처음 들어올 때 오늘의 밸런스 게임 3개를 고르면 바로 광장으로 간다.
import { api, errorText, tokens } from './api.js';
import { guardHtml, talker, talkHtml } from './talk.js';
import { runLoveTest } from './tests.js';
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

export async function startPage(app, sub, onSignedOut) {
  app.innerHTML = `<section class="intro gate-stage" data-phase="dialogue" aria-label="문지기 안내">
    <div class="intro-landscape" aria-hidden="true">${themeImage('interior', 'class="intro-exterior"')}</div>${themeAmbient()}
    <div class="intro-theme"><button type="button" id="stageOut">로그아웃</button></div>
    ${guardHtml()}<div class="stage-note"></div><div class="stage-work" hidden></div>${talkHtml}</section>`;
  const stage = app.querySelector('.gate-stage');
  const work = stage.querySelector('.stage-work');
  const note = stage.querySelector('.stage-note');
  const talk = talker(stage, true);
  stage.querySelector('#stageOut').onclick = onSignedOut;
  const alive = () => stage.isConnected;

  const say = async (line, options, step) => {
    stage.dataset.mode = 'talk';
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

  /** 홀 안쪽에서 문지기가 걸어와 제자리에 서고, 손으로 안내한다. 발끝까지 보인다. */
  const approach = async () => {
    stage.dataset.mode = 'walk';
    note.innerHTML = '';
    talk.panel.hidden = true;
    work.hidden = true;
    const guard = stage.querySelector('.intro-guard');
    await guard.decode().catch(() => {});
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || !alive()) return;
    const box = guard.getBoundingClientRect();
    const rise = Math.max(0, box.bottom - stage.clientHeight * 0.8); // 발이 홀 안쪽 바닥에 닿는 높이
    const from = `translate(${stage.clientWidth / 2 - (box.left + box.width / 2)}px, ${-rise}px) scale(.34)`;
    const walk = guard.animate([{ transform: from, opacity: 0 }, { opacity: 1, offset: 0.12 }, { transform: 'none', opacity: 1 }], {
      duration: 2400,
      easing: 'cubic-bezier(.35, .1, .45, 1)',
    });
    const steps = guard.animate([{ translate: '-3px 0', rotate: '-.7deg' }, { translate: '0 -9px', rotate: '0deg' }, { translate: '3px 0', rotate: '.7deg' }], {
      duration: 400,
      iterations: 6,
      direction: 'alternate',
      easing: 'ease-in-out',
    });
    await Promise.all([walk.finished, steps.finished]).catch(() => {});
    guard.animate([{ rotate: '0deg', translate: '0 0' }, { rotate: '2.2deg', translate: '10px 0' }, { rotate: '0deg', translate: '0 0' }], { duration: 900, easing: 'ease-in-out' });
  };

  /** 가운데에 밸런스 게임 한 문항을 띄우고 고른 보기를 돌려준다. */
  const versus = (game, step) =>
    new Promise(done => {
      stage.dataset.mode = 'work';
      talk.panel.hidden = true;
      work.hidden = false;
      work.innerHTML = `<div class="box question versus"><small>${step}</small><h2>${esc(game.body)}</h2>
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
    await say(`${joining.get() ? '유형 테스트를 마쳤네요!' : '오늘도 와 줘서 반가워요!'} 이쪽에서 오늘의 밸런스 게임에 참여해 보세요.`, ['참여하기'], '오늘의 밸런스 게임');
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

  const flow = async () => {
    let j = await journey(true);
    if (!j.test_done) joining.set(true);
    while (!j.test_done) {
      await say('먼저 연애 유형을 알아볼게요. 20문항이고, 더 마음이 가는 쪽을 고르면 돼요.', ['테스트하러 가기'], '유형 테스트');
      await test((root, on) => runLoveTest(root, 'RECEIVE', on));
      j = await journey(true);
    }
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
