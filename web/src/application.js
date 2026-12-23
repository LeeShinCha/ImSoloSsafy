// 애정촌 입주 신청서. 궁궐 그림 위에 신청서 한 장을 놓고 한 단계에 하나씩 묻는다.
// 이름 → 출생년도 → 기수 → 캠퍼스 → 반 → 현재 상태. 종이 모양은 매칭 준비(join.js)도 같이 쓴다.
import { CAMPUSES } from '../../app/src/labels.ts';
import { themeImage } from './theme.js';
import { busy, chips, chosen, esc } from './ui.js';

const STEPS = [
  ['real_name', '이름', '어떻게 불러 드릴까요?', '실명을 적어 주세요.'],
  ['birth_year', '출생년도', '몇 년에 태어나셨나요?', ''],
  ['generation', '기수', '싸피 몇 기인가요?', ''],
  ['campus', '캠퍼스', '어느 캠퍼스에 다니세요?', ''],
  ['class_group', '반', '몇 반인가요?', '반은 다른 사람에게 보이지 않아요.'],
  ['relation', '현재 상태', '지금 어떤 마음으로 오셨어요?', '마이페이지에서 언제든 바꿀 수 있어요.'],
];
const LAST = STEPS.length - 1;
const RELATIONS = [['SOLO', '솔로'], ['COUPLE', '커플'], ['LATER', '그냥 둘러보기']];
const CAMPUS_ORDER = ['SEOUL', 'DAEJEON', 'BUSAN', 'GUMI', 'GWANGJU'];
const CLASS_COUNTS = { SEOUL: 22, DAEJEON: 6, BUSAN: 4, GUMI: 4, GWANGJU: 4 };
const OLDEST = 1950;
const ADULT_AGE = 19; // 연 나이

function choices(key, campus) {
  const [year, month] = new Date().toLocaleDateString('sv', { timeZone: 'Asia/Seoul' }).split('-').map(Number);
  if (key === 'birth_year') {
    const youngest = Math.min(year - ADULT_AGE, 2015);
    return Array.from({ length: youngest - OLDEST + 1 }, (_, i) => [youngest - i, `${youngest - i}년`]);
  }
  if (key === 'generation') {
    // 한 해에 두 기수(1월·7월)가 들어오고, 두 기수가 함께 다닌다
    const first = 14 + (year - 2026) * 2 + (month >= 7 ? 1 : 0);
    return [first, first + 1].map(n => [n, `${n}기`]);
  }
  if (key === 'campus') return CAMPUS_ORDER.map(id => CAMPUSES.find(([code]) => code === id));
  return Array.from({ length: CLASS_COUNTS[campus] }, (_, i) => [String(i + 1), `${i + 1}반`]);
}

export const palace = `<div class="paper-palace" aria-hidden="true">${themeImage('interior')}</div>`;

const petals = `<svg viewBox="0 0 32 32" aria-hidden="true">${[0, 72, 144, 216, 288]
  .map(r => `<path transform="rotate(${r} 16 16)" d="M16 17 C8 12 9 4 13 2 L16 5 L19 2 C23 4 24 12 16 17Z"/>`)
  .join('')}<circle cx="16" cy="16" r="3.6"/></svg>`;

/** 꽃이 한 칸씩 옮겨 가는 진행 막대 */
export const petalProgress = (title, step, total) => `<div class="petal-caption"><span>${title}</span><b>${step} / ${total}</b></div>
  <div class="petal-track" role="progressbar" aria-label="${title} 진행 단계" aria-valuemin="1" aria-valuenow="${step}" aria-valuemax="${total}">
    ${Array.from({ length: total }, (_, i) => `<span class="${i < step ? 'filled' : ''}">${i + 1 === step ? petals : ''}</span>`).join('')}</div>`;

/** 메뉴를 가리고 화면 전체에 궁궐과 신청서를 띄운다. */
export function openPaper(app, out, onOut) {
  app.innerHTML = `<section class="gate-stage paper-stage" aria-label="애정촌 입주 신청서">${palace}
    <div class="intro-theme"><button type="button" id="stageOut">${out}</button></div>
    <div class="paper-place"></div></section>`;
  app.querySelector('#stageOut').onclick = onOut;
  return app.querySelector('.paper-place');
}

/** 긴 목록은 탭 한 번으로 지나가고, 화살표로 안에서 움직인다. 고른 값이 보이게 맞춰 둔다. */
function listKeys(group) {
  const buttons = [...group.querySelectorAll('button')];
  const current = group.querySelector('[aria-pressed="true"]');
  const setStop = active => buttons.forEach(b => {
    b.tabIndex = b === active ? 0 : -1;
  });
  setStop(current ?? buttons[0]);
  group.onfocusin = e => setStop(e.target);
  group.onkeydown = e => {
    const i = buttons.indexOf(e.target);
    const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: buttons.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    buttons[next]?.focus();
  };
  if (current) group.scrollTop = current.offsetTop - group.clientHeight / 2 + current.offsetHeight / 2;
}

/**
 * 신청서를 진행한다. 마지막 단계는 고르면 바로 onPick(상태)을 부른다.
 * - values: 적은 값. 단계를 옮길 때마다 onSave(values, 단계)로 알린다
 * - onExit: 첫 단계에서 '이전'을 눌렀을 때. 없으면 버튼을 보이지 않는다
 * - relationOnly: 이미 가입한 사람이 현재 상태만 고른다
 */
export function runApplication(root, { values = {}, step = 0, onSave = () => {}, onExit, onPick, relationOnly = false }) {
  let index = relationOnly ? LAST : step;
  const move = to => {
    index = to;
    onSave(values, index);
    render();
  };
  function render() {
    const [key, label, question, hint] = STEPS[index];
    const list = index > 0 && index < LAST;
    const control = index === 0
      ? `<input name="real_name" required maxlength="50" autocomplete="name" aria-label="이름(실명)" placeholder="이름(실명)" value="${esc(values.real_name ?? '')}">`
      : list
        ? chips(key, choices(key, values.campus), [values[key]], true)
        : `<div class="paper-picks">${RELATIONS.map(([code, name]) => `<button type="button" data-pick="${code}">${name}</button>`).join('')}</div>`;
    const inner = index > 0 && !relationOnly; // 신청서 안에서 돌아갈 단계가 있다
    root.innerHTML = `<form class="paper" data-step="${index + 1}">
      ${relationOnly ? '' : petalProgress('애정촌 입주 신청서', index + 1, STEPS.length)}
      <div class="paper-heading"><small>${label}</small><h2 tabindex="-1">${question}</h2>${hint ? `<p>${hint}</p>` : ''}</div>
      <div class="paper-control${list ? ' paper-list' : ''}">${control}</div>
      <p class="error" role="alert"></p>
      <div class="paper-actions">${inner || onExit ? '<button type="button" data-prev>이전</button>' : ''}${index < LAST ? '<button class="primary" type="submit">다음</button>' : ''}</div>
    </form>`;
    const form = root.querySelector('form');
    const next = form.querySelector('.primary');
    const group = form.querySelector('[data-chips]');
    const read = () => (index === 0 ? form.elements.real_name.value.trim() : chosen(key, form)[0]);
    const record = () => {
      const picked = read();
      if (key === 'campus' && picked !== values.campus) delete values.class_group;
      values[key] = picked;
    };
    root.closest('.gate-stage').scrollTop = 0;
    form.querySelector('h2').focus({ preventScroll: true });
    if (group) {
      group.dataset.required = '1'; // 다시 눌러도 고른 값이 풀리지 않는다
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', label);
      listKeys(group);
    }
    const prev = form.querySelector('[data-prev]');
    if (prev) {
      prev.onclick = () => {
        if (index < LAST) record();
        if (inner) move(index - 1);
        else {
          onSave(values, index);
          onExit();
        }
      };
    }
    if (index === LAST) {
      form.onsubmit = e => e.preventDefault();
      form.querySelectorAll('[data-pick]').forEach(b => {
        b.onclick = () => busy(b, async () => {
          form.inert = true;
          try {
            await onPick(b.dataset.pick);
          } finally {
            form.inert = false;
          }
        });
      });
      return;
    }
    const update = () => {
      next.disabled = !read();
    };
    form.onchange = form.oninput = update;
    update();
    form.onsubmit = e => {
      e.preventDefault();
      if (!read()) return;
      record();
      move(index + 1);
    };
  }
  render();
}

/** 신청서에 적은 값을 가입 API 모양으로 */
export const basicsOf = values => ({
  real_name: values.real_name,
  birth_year: Number(values.birth_year),
  generation: Number(values.generation),
  campus: values.campus,
  class_group: values.class_group,
});
