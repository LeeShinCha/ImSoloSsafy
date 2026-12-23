// 화면 조각과 작은 도구. 모든 사용자 입력·서버 글자는 esc()를 거쳐 넣는다.
import { errorText } from './api.js';
import { CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { art, artKey, charName, describeCharacter } from './avatars.js';

export { art, artKey };
export { loading } from './palace-loading.js';

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export const esc = v =>
  String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export const head = (en, title, link = '', character) =>
  `<div class="sectionhead"><div><div class="eyebrow">${esc(en)}</div><h2>${character ? characterName(character) : esc(title)}</h2></div>${link}</div>`;

// 목록에서 연 편집기는 기존 방문 기록으로 돌아간다. 주소로 바로 연 경우에만 목록으로 교체한다.
export function returnFromEditor(fromJoin) {
  const parent = fromJoin ? '#join' : '#me';
  if (history.state?.editorParent === parent) history.back();
  else location.replace(parent);
}

export const characterName = code => `<span data-character-name="${esc(code)}">${esc(charName(code))}</span>`;
export const characterStory = (code, field) =>
  `<span data-character-story="${esc(code)}" data-story-field="${field}">${esc(describeCharacter(code)[field])}</span>`;

document.addEventListener('themechange', () => {
  for (const name of document.querySelectorAll('[data-character-name]')) {
    name.textContent = charName(name.dataset.characterName);
  }
  for (const story of document.querySelectorAll('[data-character-story]')) {
    story.textContent = describeCharacter(story.dataset.characterStory)[story.dataset.storyField];
  }
});

export function characterCard(code, href = `#type/${code}`) {
  const c = CHARACTERS[code];
  if (!c) {
    return '';
  }
  return `<a class="card" href="${href}"><img class="portrait role-emblem" src="${art(code)}" alt=""><div class="info"><span class="tags">${esc(
    characterTags(code),
  )}</span><strong>${characterName(code)}</strong></div></a>`;
}

export function characterChip(code, link = true) {
  const c = CHARACTERS[code];
  if (!c) {
    return '';
  }
  const inner = `<img class="role-emblem" src="${art(code)}" alt="">${characterName(code)}`;
  return link ? `<a class="chip-char" href="#type/${code}">${inner}</a>` : `<span class="chip-char">${inner}</span>`;
}

/** 유형 상세의 어울리는 유형: 그림을 크게 보여 주고 이름을 아래에 적는다. */
export const characterPairs = (title, codes) =>
  `<section class="pair"><h3>${title}</h3><div class="pair-grid">${codes
    .filter(code => CHARACTERS[code])
    .map(
      code => `<a class="pair-card" href="#type/${code}"><img src="${art(code)}" alt=""><strong>${characterName(code)}</strong><small>${esc(characterTags(code))}</small></a>`,
    )
    .join('')}</div></section>`;

export const bar = (label, percent, strong = false) =>
  `<div class="bar${strong ? ' strong' : ''}"><span>${esc(label)}</span><div class="track"><div class="fill" style="width:${Math.max(
    0,
    Math.min(100, Number(percent) || 0),
  )}%"></div></div><span>${Number(percent) || 0}%</span></div>`;

/** 여러 개 고르기(토글) 칩. 고른 값은 data-on 으로 읽는다. */
export const chips = (name, options, selected = [], single = false) =>
  `<div class="chips" data-chips="${esc(name)}" data-single="${single ? 1 : 0}">${options
    .map(
      ([value, label]) =>
        `<button type="button" data-value="${esc(value)}" aria-pressed="${selected.map(String).includes(String(value))}">${esc(
          label,
        )}</button>`,
    )
    .join('')}</div>`;

export function bindChips(root = document) {
  root.addEventListener('click', e => {
    const btn = e.target.closest('[data-chips] button');
    if (!btn) {
      return;
    }
    const group = btn.parentElement;
    if (group.dataset.single === '1') {
      const was = btn.getAttribute('aria-pressed') === 'true';
      $$('button', group).forEach(b => b.setAttribute('aria-pressed', 'false'));
      btn.setAttribute('aria-pressed', String(!was || group.dataset.required === '1'));
    } else {
      btn.setAttribute('aria-pressed', String(btn.getAttribute('aria-pressed') !== 'true'));
    }
    group.dispatchEvent(new Event('change', { bubbles: true }));
  });
}

export const chosen = (name, root = document) =>
  $$(`[data-chips="${name}"] button[aria-pressed=true]`, root).map(b => b.dataset.value);

const dialog = () => $('#dialog');
export function modal(html) {
  $('#inside').innerHTML = html;
  if (!dialog().open) {
    dialog().showModal();
  }
}
export const closeModal = () => dialog().open && dialog().close();

let toastTimer;
export function toast(message) {
  let el = $('.toast');
  if (!el) {
    el = document.createElement('div');
    el.className = 'toast';
    el.setAttribute('role', 'status');
    document.body.append(el);
  }
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 2600);
}

/** 버튼을 잠그고 action을 실행한다. 실패하면 errEl(또는 버튼 근처 .error)에 문구를 쓴다. */
export async function busy(button, action, errEl) {
  const target = errEl ?? button?.closest('form, .box, dialog, main')?.querySelector('.error');
  if (button?.disabled) {
    return undefined;
  }
  if (button) {
    button.disabled = true;
  }
  if (target) {
    target.textContent = '';
  }
  try {
    return await action();
  } catch (e) {
    if (target) {
      target.textContent = errorText(e);
    } else {
      toast(errorText(e));
    }
    return undefined;
  } finally {
    if (button) {
      button.disabled = false;
    }
  }
}

export function confirmBox(question, okLabel, onOk) {
  modal(
    `<h2>확인해 주세요</h2><p>${esc(question)}</p><p class="error"></p><div class="flex"><button type="button" id="ok" class="primary">${esc(
      okLabel,
    )}</button><button type="button" id="cancel">취소</button></div>`,
  );
  $('#cancel').onclick = closeModal;
  $('#ok').onclick = e => busy(e.currentTarget, async () => {
    await onOk();
    closeModal();
  });
}

// 보안 설정(CSP)이 태그 안의 onclick을 막으므로, 다시 시도는 아래에서 한 번에 듣는다.
export const failed = e =>
  `<div class="box"><h2>불러오지 못했어요</h2><p>${esc(errorText(e))}</p><button type="button" data-reload>다시 시도</button></div>`;
document.addEventListener('click', e => {
  if (e.target.closest?.('[data-reload]')) location.reload();
});

export const dateOf = iso => {
  const d = new Date(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일`;
};

