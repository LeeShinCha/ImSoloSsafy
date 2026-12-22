// 로그인·서버 없이 연애테스트 6종을 본다. 제품 빌드(web/dist)에 들어가지 않는다.
import '../src/style.css';
import '../src/layout.css';
import '../src/flow.css';
import '../src/map.css';
import '../src/lovetest/lovetest.css';
import { esc } from '../src/ui.js';
import { LOVETESTS, lovetestProgress, openLovetest } from '../src/lovetest/index.js';

const root = document.querySelector('#app');
const list = () => {
  history.replaceState(null, '', location.pathname);
  root.innerHTML = ['가볍게 테스트', '이야기 속으로']
    .map(group => `<h2>${group}</h2><div class="two">${LOVETESTS.filter(t => t.group === group)
      .map(t => `<button type="button" class="box" data-id="${t.id}"><strong>${esc(t.title)}</strong><br>${esc(t.lead)}<br><small>${esc(t.length)} · ${esc(lovetestProgress(t.id).label)}</small></button>`)
      .join('')}</div>`)
    .join('');
  root.querySelectorAll('[data-id]').forEach(b => {
    b.onclick = () => open(b.dataset.id);
  });
};
const open = id => {
  history.replaceState(null, '', `${location.pathname}?t=${id}`);
  if (!openLovetest(root, id, { onExit: list })) list();
};
const first = new URLSearchParams(location.search).get('t');
if (first) open(first);
else list();
