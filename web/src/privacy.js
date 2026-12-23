// 개인정보 처리방침 (초안). 글은 app/src/content/privacy.ts = docs/policies/privacy-policy.md.
import { privacyBlocks } from '../../app/src/content/privacy.ts';
import { esc } from './ui.js';

export function privacyHtml() {
  let list = false;
  const out = [];
  for (const b of privacyBlocks()) {
    const item = b.kind === 'li' || b.kind === 'row';
    if (item && !list) out.push('<ul>');
    if (!item && list) out.push('</ul>');
    list = item;
    const t = esc(b.text.replace('내 프로필 > 동의 관리', '설정 > 동의 관리'));
    out.push(
      b.kind === 'h1' ? `<h2>${t}</h2>` : b.kind === 'h2' ? `<h3>${t}</h3>` : b.kind === 'h3' ? `<p><b>${t}</b></p>` : item ? `<li>${t}</li>` : `<p>${t}</p>`,
    );
  }
  if (list) out.push('</ul>');
  return `<div class="policy">${out.join('')}</div>`;
}

export function privacyPage(app) {
  app.innerHTML = `<div class="narrow"><div class="box">${privacyHtml()}</div><p><a href="#home">돌아가기</a></p></div>`;
}
