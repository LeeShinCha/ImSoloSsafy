// 구현점 2·3·4 화면을 페이지 안에 띄운다. 코드가 커서 처음 열 때만 받는다.
import { failed } from './ui.js';

let loaded;
const load = () => (loaded ??= import('./community/index.jsx'));

/** 화면을 옮길 때마다 부른다. 채팅처럼 계속 새로 고치던 화면을 멈춘다. */
export const leaveCommunity = async () => {
  if (loaded) (await loaded).unmount();
};

export async function showCommunity(app, html, name) {
  app.innerHTML = `${html}<div class="community-panel"><p class="muted">불러오는 중이에요…</p></div>`;
  const panel = app.querySelector('.community-panel');
  try {
    const { mount } = await load();
    if (!panel.isConnected) return; // 그사이 다른 메뉴로 옮겼다
    mount(panel, name);
  } catch (e) {
    panel.innerHTML = failed(e);
  }
}
