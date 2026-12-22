// AI 사연 분석 결과를 판정단의 말로 보여 준다. 점수·이유·조언은 모두 서버(구현점 3)가 준 값이고 여기서 만들지 않는다.
import { esc } from './ui.js';
import { JUDGES, SPEAKERS, judgeFace, judgeSays } from './judges.js';

const BASIS = { STATED: '쓴 내용', INFERRED: 'AI 추정' };
const points = list =>
  `<ul class="judge-points">${list
    .map(p => `<li><span class="basis ${p.basis === 'STATED' ? '' : 'guess'}">${BASIS[p.basis] ?? ''}</span>${esc(p.claim)}</li>`)
    .join('')}</ul>`;
const find = (r, code) => r.analyses?.find(a => a.persona_code === code)?.body;

const speech = a => `<p class="judge-open">${esc(a.headline)}</p><h4>이렇게 본 이유</h4>${points(a.points)}<h4>조언</h4><p>${esc(a.advice)}</p>`;

/** 행동 코치의 짐승 솔루션 (F3-05). 과제는 운영자가 승인한 것만 서버에서 온다. */
function coach(a, plans) {
  return judgeSays(
    'COACH',
    `<p class="eyebrow">세상에 나쁜 인간은 없다 · 짐승 솔루션</p>${speech(a)}${
      plans.length
        ? `<h4>실천 과제</h4>${plans
            .map(p => `<div class="beast-plan"><strong>${esc(p.label)}</strong>${p.note ? `<p>${esc(p.note)}</p>` : ''}<ol>${p.steps.map(s => `<li>${esc(s.text)}</li>`).join('')}</ol></div>`)
            .join('')}<p class="muted">해낸 과제는 아래 ‘코칭 보기’에서 체크할 수 있어요.</p>`
        : ''
    }`,
  );
}

/** 결과 화면 위에 그린다. 처음 말하는 사람은 사연마다 정해져 있고, 다른 두 명으로 바꿔 들을 수 있다. */
export function mountVerdict(root, r, plans = []) {
  const v = r.verdict;
  const able = SPEAKERS.filter(code => find(r, code));
  if (!able.length) return;
  const beast = find(r, 'COACH');
  let who = able[r.id % able.length] ?? able[0];
  const draw = () => {
    root.innerHTML = `<section class="verdict-stage" aria-label="판정단의 말">
      ${
        v.result === 'SCORED' && v.trash_a != null
          ? `<div class="trash-meter"><div><small>내 행동 돌아보기</small><strong>${v.trash_a}<i>/ 100</i></strong></div>
             <div class="trash-track" role="img" aria-label="내 행동 돌아보기 ${v.trash_a}점"><span style="width:${v.trash_a}%"></span></div>
             <small>책임 비율: 나 ${v.responsibility_a}% · 상대 ${v.responsibility_b}%</small></div>`
          : ''
      }
      ${judgeSays(who, speech(find(r, who)))}
      ${
        able.length > 1
          ? `<div class="judge-switch" role="group" aria-label="다른 판정단 의견 듣기">${able
              .map(c => `<button type="button" data-who="${c}" aria-pressed="${c === who}">${judgeFace(c)}<span>${JUDGES[c].name}</span></button>`)
              .join('')}</div>`
          : ''
      }
      ${beast ? coach(beast, plans) : ''}
      <p class="muted">판정단은 우리가 만든 캐릭터예요. ${esc(r.disclaimer)}</p></section>`;
    root.querySelectorAll('[data-who]').forEach(b => {
      b.onclick = () => {
        who = b.dataset.who;
        draw();
        root.querySelector(`[data-who="${who}"]`)?.focus({ preventScroll: true });
      };
    });
  };
  draw();
}
