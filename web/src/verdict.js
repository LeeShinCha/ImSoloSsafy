// AI 사연 분석 결과를 판정단의 말로 보여 준다. 점수·이유·조언은 모두 서버(구현점 3)가 준 값이고 여기서 만들지 않는다.
import { esc } from './ui.js';
import { JUDGES, SPEAKERS, judgeFace, judgeSays } from './judges.js';

const BASIS = { STATED: '쓴 내용', INFERRED: 'AI 추정' };
const points = list =>
  `<ul class="judge-points">${list
    .map(p => `<li><span class="basis ${p.basis === 'STATED' ? '' : 'guess'}">${BASIS[p.basis] ?? ''}</span>${esc(p.claim)}</li>`)
    .join('')}</ul>`;
const find = (r, code) => r.analyses?.find(a => a.persona_code === code);

const speech = a => [
  `<p class="judge-open">${esc(a.headline)}</p>`,
  a.points.length ? `<h4>이렇게 본 이유</h4>${points(a.points)}` : '',
  a.advice ? `<h4>조언</h4><p>${esc(a.advice)}</p>` : '',
];

/** 행동 코치의 짐승 솔루션 (F3-05). 과제는 운영자가 승인한 것만 서버에서 온다. */
const coach = (a, plans) =>
  judgeSays('COACH', a.display_name, [
    ...speech(a.body),
    plans.length
      ? `<h4>짐승 솔루션 · 실천 과제</h4>${plans
          .map(p => `<div class="beast-plan"><strong>${esc(p.label)}</strong>${p.note ? `<p>${esc(p.note)}</p>` : ''}<ol>${p.steps.map(s => `<li>${esc(s.text)}</li>`).join('')}</ol></div>`)
          .join('')}<p class="muted">해낸 과제는 아래 ‘코칭 보기’에서 체크할 수 있어요.</p>`
      : '',
  ]);

/** 책임 비율은 넓이로, 내 행동 점수는 막대로. 숫자는 서버가 준 그대로다. */
function scores(v) {
  if (v.result !== 'SCORED' || v.trash_a == null) return '';
  const [a, b] = [v.responsibility_a, v.responsibility_b];
  const rest = Math.max(100 - a - b, 0); // 세 사람 이상 사연에서 나와 상대가 아닌 사람들의 몫
  const cell = (name, percent, cls) => (percent > 0 ? `<div class="${cls}" style="flex-grow:${percent}"><small>${name}</small><strong>${percent}%</strong></div>` : '');
  return `<div class="verdict-score"><h2>책임 비율</h2>
      <div class="share-field" role="img" aria-label="책임 비율: 나 ${a}%, 상대 ${b}%${rest ? `, 그 밖의 사람 ${rest}%` : ''}">${cell('나', a, 'share-me')}${cell('상대', b, 'share-other')}${cell('그 밖', rest, 'share-rest')}</div>
      <div class="self-score"><span>내 행동 돌아보기</span><strong>${v.trash_a}<i>/ 100</i></strong></div>
      <div class="self-track" role="img" aria-label="내 행동 돌아보기 ${v.trash_a}점"><span style="width:${v.trash_a}%"></span></div></div>`;
}

/** 결과 화면 위에 그린다. 처음 말하는 사람은 사연마다 정해져 있고, 다른 두 명으로 바꿔 들을 수 있다. 그렸으면 true. */
export function mountVerdict(root, r, plans = []) {
  const able = SPEAKERS.filter(code => find(r, code));
  if (!able.length) return false;
  const beast = find(r, 'COACH');
  let who = able[r.id % able.length] ?? able[0];
  const draw = () => {
    const now = find(r, who);
    root.innerHTML = `<section class="verdict-stage" aria-label="판정단의 말">${scores(r.verdict)}
      ${
        able.length > 1
          ? `<div class="judge-switch" role="group" aria-label="다른 판정단 의견 듣기">${able
              .map(c => `<button type="button" data-who="${c}" aria-pressed="${c === who}">${judgeFace(c)}<span>${esc(find(r, c).display_name)}</span><small>${JUDGES[c].role}</small></button>`)
              .join('')}</div>`
          : ''
      }
      ${judgeSays(who, now.display_name, speech(now.body))}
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
  return true;
}
