// 애정촌 입주 신청서. 궁궐 그림 위에 책 한 권을 펼쳐 놓는다. 오른쪽에서 한 단계에 하나씩 묻고, 적은 것은 왼쪽 입주 기록에 남는다.
// 이름 → 출생연도 → 기수 → 캠퍼스 → 반 → 연애 상태. 책 모양은 매칭 준비(join.js)도 같이 쓴다.
import { CAMPUSES } from '../../app/src/labels.ts';
import { themeImage } from './theme.js';
import { busy, chips, chosen, esc } from './ui.js';

const STEPS = [
  ['real_name', '이름', '어떻게 불러 드릴까요?', '닉네임은 10자까지 입력할 수 있어요.'],
  ['birth_year', '출생연도', '몇 년에 태어나셨나요?', ''],
  ['generation', '기수', '싸피 몇 기인가요?', ''],
  ['campus', '캠퍼스', '어느 캠퍼스에 다니세요?', '현재 교육받고 있는 캠퍼스를 골라 주세요.'],
  ['class_group', '반', '몇 반인가요?', '반은 다른 사람에게 보이지 않아요.'],
  ['relation', '연애 상태', '지금은 솔로인가요, 커플인가요?', '마이페이지에서 언제든 바꿀 수 있어요.'],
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

// 애정촌의 풍경과 인물을 조합한 닉네임. 가장 긴 조합도 10자 이내다.
const MOODS = [
  '수줍은', '설레는', '다정한', '해맑은', '눈웃음치는', '엉뚱한', '느긋한', '당찬', '낭만적인', '웃음많은',
  '달빛아래', '별헤는', '꽃길걷는', '봄을닮은', '시를쓰는', '편지쓰는', '사랑찾는', '꿈꾸는', '노래하는', '풍류즐기는',
];
const VILLAGERS = [
  '선비', '도령', '낭자', '서생', '시인', '화공', '나그네', '풍류객',
  '꽃사슴', '산토끼', '다람쥐', '여우', '아기호랑이', '꾀꼬리', '파랑새', '원앙',
];
const NICKNAMES = MOODS.flatMap(mood => VILLAGERS.map(villager => mood + villager));
function drawNickname(current) {
  const options = NICKNAMES.filter(name => name !== current);
  return options[Math.floor(Math.random() * options.length)];
}

export const palace = `<div class="paper-palace" aria-hidden="true">${themeImage('interior')}</div>`;

const flower = `<svg class="book-flower" viewBox="0 0 32 32" aria-hidden="true">${Array.from({ length: 8 }, (_, i) => `<ellipse transform="rotate(${i * 45} 16 16)" cx="16" cy="7" rx="4" ry="6"/>`).join('')}<circle cx="16" cy="16" r="7"/><circle class="heart" cx="16" cy="16" r="3"/></svg>`;
const line = path => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`;
const BACK = line('M14 6l-6 6 6 6');
const NEXT = line('M5 12h14M13 6l6 6-6 6');
const AGAIN = line('M20 10a8 8 0 0 0-14-3L4 10m0-6v6h6M4 14a8 8 0 0 0 14 3l2-3m0 6v-6h-6');
const seal = '<span class="book-seal" aria-hidden="true">애정<br>촌<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="square"><path d="M10 4 4.5 6v13M4.5 12H10M4.5 18l5.5-1M13.5 5H20v11.5h-3M13.5 5v16"/></svg></span>';

const two = n => String(n).padStart(2, '0');
/** 꽃이 한 칸씩 옮겨 가는 진행 막대 */
export const petalProgress = (title, step, total) => `<div class="petal-caption"><span>${title}</span><b><em>${two(step)}</em> / ${two(total)}</b></div>
  <div class="petal-track" role="progressbar" aria-label="${title} 진행 단계" aria-valuemin="1" aria-valuenow="${step}" aria-valuemax="${total}">
    ${Array.from({ length: total }, (_, i) => `<span class="${i < step ? 'filled' : ''}">${i + 1 === step ? flower : ''}</span>`).join('')}</div>`;

/** 펼친 책의 왼쪽: 애정촌 그림과 지금까지 적은 것. rows는 [이름, 값]이고 값이 없으면 줄표로 보인다. */
export const bookRecord = (note, name, rows) => `<aside class="book-record" aria-label="${note}">
  <div class="book-mast"><strong>${flower}애정촌</strong><span>${note}</span></div>
  <div class="book-view" aria-hidden="true">${themeImage('exterior')}</div>
  <div class="book-name"><b>${esc(name)}</b>${seal}</div>
  <dl>${rows.map(([key, value]) => `<div${value ? '' : ' class="empty"'}><dt>${key}</dt><dd>${value ? esc(value) : '—'}</dd></div>`).join('')}</dl></aside>`;

/** 메뉴를 가리고 화면 전체에 궁궐과 신청서를 띄운다. */
export function openPaper(app, onOut) {
  app.innerHTML = `<section class="gate-stage paper-stage" aria-label="애정촌 입주 신청서">${palace}
    <p class="paper-brand">${flower}나는 쏠로싸피</p>
    <div class="intro-theme"><button type="button" id="stageOut">로그아웃</button></div>
    <div class="paper-place"></div></section>`;
  app.querySelector('#stageOut').onclick = onOut;
  return app.querySelector('.paper-place');
}

/** 이전·다음 버튼의 모양 */
export const backLabel = text => `${BACK}<span>${text}</span>`;
export const nextLabel = text => `<span>${text}</span>${NEXT}`;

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
 * - relationOnly: 이미 가입한 사람이 연애 상태만 다시 고른다
 */
export function runApplication(root, { values = {}, step = 0, onSave = () => {}, onExit, onPick, relationOnly = false }) {
  let index = relationOnly ? LAST : step;
  if (!relationOnly) values.real_name ??= drawNickname();
  const move = to => {
    index = to;
    onSave(values, index);
    render();
  };
  /** 왼쪽 입주 기록. 지금 단계에서 고르는 값은 다음으로 넘어갈 때 적힌다. */
  const recordHtml = () => {
    const rows = STEPS.slice(relationOnly ? LAST : 1).map(([key, label], i) => {
      const at = relationOnly ? LAST : i + 1;
      const known = at < index && values[key];
      return [label, known ? choices(key, values.campus).find(([value]) => String(value) === String(values[key]))?.[1] : ''];
    });
    return bookRecord('입주 기록', relationOnly ? '나의 입주 기록' : values.real_name, rows);
  };
  function render() {
    const [key, label, question, hint] = STEPS[index];
    const list = index > 0 && index < LAST;
    const control = index === 0
      ? `<div class="nickname-row"><input name="real_name" required maxlength="10" autocomplete="nickname" aria-label="이름 또는 닉네임" placeholder="이름 또는 닉네임" value="${esc(values.real_name)}">
          <button type="button" data-reroll aria-label="다른 닉네임 뽑기">${AGAIN}<span>다시 뽑기</span></button></div>`
      : list
        ? chips(key, choices(key, values.campus), [values[key]], true)
        : `<div class="paper-picks">${RELATIONS.map(([code, name]) => `<button type="button" data-pick="${code}">${name}</button>`).join('')}</div>`;
    const inner = index > 0 && !relationOnly; // 신청서 안에서 돌아갈 단계가 있다
    root.innerHTML = `<div class="book">${recordHtml()}<form class="paper" data-step="${index + 1}">
      ${relationOnly ? '' : petalProgress('애정촌 입주 신청서', index + 1, STEPS.length)}
      <div class="paper-heading"><small>${label}</small><h2 tabindex="-1">${question}</h2>${hint ? `<p>${hint}</p>` : ''}</div>
      <div class="paper-control${list ? ' paper-list' : ''}">${control}</div>
      <p class="error" role="alert"></p>
      <div class="paper-actions">${inner || onExit ? `<button type="button" data-prev>${backLabel('이전')}</button>` : ''}${index < LAST ? `<button class="primary" type="submit">${nextLabel('다음')}</button>` : ''}</div>
    </form></div>`;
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
          b.setAttribute('aria-pressed', 'true');
          const row = root.querySelector('.book-record dl > :last-child');
          row.classList.remove('empty');
          row.lastElementChild.textContent = b.textContent;
          try {
            await onPick(b.dataset.pick);
          } catch (e) {
            b.removeAttribute('aria-pressed');
            row.classList.add('empty');
            row.lastElementChild.textContent = '—';
            throw e;
          } finally {
            form.inert = false;
          }
        });
      });
      return;
    }
    const update = () => {
      next.disabled = !read();
      if (index === 0) root.querySelector('.book-name b').textContent = read() || '이름';
    };
    if (index === 0) {
      form.querySelector('[data-reroll]').onclick = () => {
        form.elements.real_name.value = drawNickname(read());
        update();
      };
    }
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
