import { CAMPUSES, DATE_STYLES } from '../../app/src/labels.ts';
import { api } from './api.js';
import { busy, chips, chosen, esc } from './ui.js';

const fields = [
  ['real_name', '이름', '어떻게 불러 드릴까요?', '닉네임은 10자까지 입력할 수 있어요.'],
  ['birth_year', '출생년도', '몇 년에 태어나셨나요?', ''],
  ['generation', '기수', '싸피 몇 기인가요?', ''],
  ['campus', '캠퍼스', '어느 캠퍼스에 다니세요?', ''],
  ['class_group', '반', '몇 반인가요?', '반은 다른 사람에게 보이지 않아요.'],
  ['relation', '연애 상태', '지금은 솔로인가요, 커플인가요?', ''],
  ['SMOKING', '흡연 여부', '담배를 피우시나요?', ''],
  ['DRINKING', '음주 여부', '술은 얼마나 자주 드세요?', ''],
  ['interests', '취미', '무엇을 할 때 즐거우세요?', ''],
  ['dates', '좋아하는 활동', '어떤 활동을 좋아하세요?', ''],
];
const picks = {
  relation: [['SOLO', '솔로'], ['COUPLE', '커플']],
  SMOKING: [['NON', '비흡연'], ['YES', '흡연']],
  DRINKING: [['NONE', '안 마심'], ['SOMETIMES', '가끔'], ['OFTEN', '자주']],
  dates: DATE_STYLES,
};

export const profileOptions = () => api.get('/auth/profile-options', { auth: false });

function choices(key, limits, campus) {
  const { generations, min_birth_year: min, max_birth_year: max, classes } = limits;
  if (key === 'birth_year') return Array.from({ length: max - min + 1 }, (_, i) => [max - i, `${max - i}년`]);
  if (key === 'generation') return generations.map(n => [n, `${n}기`]);
  if (key === 'campus') return ['SEOUL', 'DAEJEON', 'BUSAN', 'GUMI', 'GWANGJU'].map(id => CAMPUSES.find(c => c[0] === id));
  return Array.from({ length: classes[campus] }, (_, i) => [String(i + 1), `${i + 1}반`]);
}

// 애정촌의 풍경과 인물을 조합한다. 가장 긴 조합도 10자 이내다.
const moods = [
  '수줍은', '설레는', '다정한', '해맑은', '눈웃음치는', '엉뚱한', '느긋한', '당찬', '낭만적인', '웃음많은',
  '달빛아래', '별헤는', '꽃길걷는', '봄을닮은', '시를쓰는', '편지쓰는', '사랑찾는', '꿈꾸는', '노래하는', '풍류즐기는',
];
const villagers = [
  '선비', '도령', '낭자', '서생', '시인', '화공', '나그네', '풍류객',
  '꽃사슴', '산토끼', '다람쥐', '여우', '아기호랑이', '꾀꼬리', '파랑새', '원앙',
];
const nicknames = moods.flatMap(mood => villagers.map(villager => mood + villager));
function suggestedName(current) {
  const options = nicknames.filter(name => name !== current);
  return options[Math.floor(Math.random() * options.length)];
}

function nameInput(value) {
  return `<input type="text" name="real_name" required maxlength="10" autocomplete="nickname" aria-label="이름 또는 닉네임"
    value="${esc(value ?? '')}" placeholder="이름 또는 닉네임">`;
}

function basics(values) {
  return {
    real_name: values.real_name.trim(), birth_year: Number(values.birth_year), generation: Number(values.generation),
    campus: values.campus, class_group: values.class_group,
  };
}

// 마이페이지에서도 같은 선택 범위를 사용한다. 기존 회원의 이전 소속은 다른 항목을 고칠 때 유지한다.
export function editBasics(form, info, limits) {
  const area = form.querySelector('.profile-basics');
  const options = (key, campus) => {
    const list = choices(key, limits, campus);
    const keep = key !== 'class_group' || campus === info.campus;
    if (keep && !list.some(([n]) => n === info[key])) list.unshift([info[key], `${info[key]} (현재)`]);
    return `<option value="" disabled ${keep ? '' : 'selected'}>선택해 주세요</option>` +
      list.map(([n, label]) => `<option value="${esc(n)}" ${keep && n === info[key] ? 'selected' : ''}>${esc(label)}</option>`).join('');
  };
  area.innerHTML = `<label>이름 또는 닉네임 ${nameInput(info.real_name)}</label>` + fields.slice(1, 5)
    .map(([key, label]) => `<label>${label}<select name="${key}" required>${options(key, info.campus)}</select></label>`).join('');
  form.elements.campus.onchange = e => {
    form.elements.class_group.innerHTML = options('class_group', e.target.value);
  };
  return async () => {
    const next = basics(Object.fromEntries(new FormData(form)));
    if (Object.keys(next).some(k => next[k] !== info[k])) await api.put('/me/basics', next);
  };
}

const flower = `<svg viewBox="0 0 32 32" aria-hidden="true">${[0, 72, 144, 216, 288].map(r =>
  `<path transform="rotate(${r} 16 16)" d="M16 17 C8 12 9 4 13 2 L16 5 L19 2 C23 4 24 12 16 17Z"/>`).join('')}
  <circle cx="16" cy="16" r="3.6" fill="#ffdb8b"/></svg>`;

function progress(step) {
  return `<div class="petal-caption"><span>애정촌 입주 신청서</span><b>${step} / 10</b></div>
    <div class="petal-track" role="progressbar" aria-label="프로필 입력" aria-valuenow="${step}" aria-valuemax="10">
      ${fields.map((_, i) => `<span class="${i < step ? 'filled' : ''}">${i + 1 === step ? flower : ''}</span>`).join('')}
    </div>`;
}

function wizard(root, limits, values, index, { interests, cancel, signup, save }) {
  function render() {
    const [key, label, question, hint] = fields[index];
    const multi = index >= 8;
    const scroll = index >= 1 && index <= 4;
    const selected = multi ? values[key] : [values[key]];
    const list = scroll ? choices(key, limits, values.campus) : key === 'interests' ? interests : picks[key];
    const control = index === 0
      ? `<div class="nickname-row">${nameInput(values.real_name)}
          <button type="button" data-reroll aria-label="다른 닉네임 뽑기">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M20 10a8 8 0 0 0-14-3L4 10m0-6v6h6M4 14a8 8 0 0 0 14 3l2-3m0 6v-6h-6"/>
            </svg>다시 뽑기
          </button></div>`
      : chips(key, list, selected, !multi);
    root.innerHTML = `<form class="box welcome-profile" data-step="${index + 1}">
      ${progress(index + 1)}
      <div class="profile-heading"><small>${label}</small><h2 tabindex="-1">${question}</h2>${hint ? `<p>${hint}</p>` : ''}</div>
      ${multi ? '<div class="pick-count" role="status"></div>' : ''}
      <div class="profile-control ${scroll ? 'scroll-picks' : ''}">${control}</div>
      <p class="error" role="alert"></p>
      <div class="profile-actions"><button type="button" data-prev>이전</button>
      <button class="primary" type="submit">${index === 9 ? '내 캐릭터 보기' : '다음'}</button></div>
    </form>`;
    const form = root.querySelector('form');
    const group = form.querySelector('[data-chips]');
    const error = form.querySelector('.error');
    const next = form.querySelector('.primary');
    const prev = form.querySelector('[data-prev]');
    prev.hidden = !index && !signup;
    const stage = root.closest('.gate-stage');
    if (stage) stage.scrollTop = 0;
    if (group && !multi) group.dataset.required = '1';
    form.querySelector('h2').focus({ preventScroll: true });
    if (group) {
      group.setAttribute('role', 'group');
      group.setAttribute('aria-label', label);
    }
    if (scroll) {
      const buttons = [...group.querySelectorAll('button')];
      const current = group.querySelector('[aria-pressed=true]');
      // 긴 연도 목록을 탭 한 번으로 건너뛰고 화살표로 이동할 수 있게 한다.
      const setStop = active => buttons.forEach(b => { b.tabIndex = b === active ? 0 : -1; });
      setStop(current ?? buttons[0]);
      group.onfocusin = event => setStop(event.target);
      group.onkeydown = event => {
        const i = buttons.indexOf(event.target);
        const target = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: buttons.length - 1 }[event.key];
        if (target === undefined) return;
        event.preventDefault();
        buttons[target]?.focus();
      };
      if (current) group.scrollTop = current.offsetTop - group.clientHeight / 2 + current.offsetHeight / 2;
    }
    const read = () => {
      if (!index) return form.elements.real_name.value.trim();
      const items = chosen(key, form);
      return multi ? items : items[0];
    };
    const update = () => {
      const v = read();
      const limit = key === 'interests' && v.length >= 10;
      if (key === 'interests') group.querySelectorAll('button').forEach(b => {
        b.disabled = limit && b.getAttribute('aria-pressed') === 'false';
      });
      if (multi) {
        const left = 3 - v.length;
        form.querySelector('.pick-count').textContent = left > 0
          ? `${v.length}개 선택 · ${left}개 더 골라 주세요` : `${v.length}개 선택${key === 'interests' ? ' · 최대 10개' : ' 완료'}`;
      }
      next.disabled = multi ? v.length < 3 || (key === 'interests' && v.length > 10) : !v?.length;
      error.textContent = '';
    };
    if (!index) {
      const input = form.elements.real_name;
      form.querySelector('[data-reroll]').onclick = () => {
        input.value = suggestedName(input.value.trim());
        update();
      };
    }
    form.onchange = form.oninput = update;
    update();
    const record = () => {
      const picked = read();
      if (key === 'campus' && picked !== values.campus) delete values.class_group;
      values[key] = picked;
    };
    prev.onclick = () => {
      record();
      if (!index) return cancel();
      index--;
      render();
    };
    form.onsubmit = e => {
      e.preventDefault();
      update();
      if (next.disabled) return;
      record();
      if ((index === 4 && signup) || index === 9) {
        busy(next, async () => {
          form.inert = true;
          try {
            if (index === 4) await signup(basics(values));
            else await save(basics(values), values);
          } finally {
            form.inert = false;
          }
        });
        return;
      }
      index++;
      render();
    };
  }
  render();
}

// 인증 코드와 동의는 인증 화면에서만 보관한다. 5번째 항목까지 받으면 가입 API를 호출한다.
export function signupBasics(root, limits, cancel, signup, values) {
  values.real_name ??= suggestedName();
  wizard(root, limits, values, 0, { cancel, signup });
}

export async function welcomeProfile(root, relation) {
  const [limits, info, interests, mine, profile] = await Promise.all([
    profileOptions(), api.get('/me/basics'), api.get('/interests'), api.get('/me/traits'),
    api.get('/me/profile').catch(error => {
      if (error.code === 'PROFILE_NOT_FOUND') return {};
      throw error;
    }),
  ]);
  if (!root.isConnected) return;
  const values = { ...info, ...mine.traits, relation, interests: profile.interest_ids ?? [], dates: profile.date_styles ?? [] };
  return new Promise(done => {
    wizard(root, limits, values, 5, {
      interests: interests.map(i => [i.id, i.name]),
      async save(next, v) {
        if (Object.keys(next).some(k => next[k] !== info[k])) await api.put('/me/basics', next);
        const { name, campus, photos, ...saved } = profile;
        await api.put('/me/profile', { ...saved, interest_ids: v.interests.map(Number), date_styles: v.dates });
        await api.put('/me/traits', { traits: { ...mine.traits, SMOKING: v.SMOKING, DRINKING: v.DRINKING } });
        await api.post('/me/relationship', { status: v.relation });
        done();
      },
    });
  });
}
