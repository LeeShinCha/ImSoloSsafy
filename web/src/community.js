// 구현점 2·3·4 화면을 페이지 안에 띄운다. 코드가 커서 처음 열 때만 받는다.
import { failed, loading } from './ui.js';

let loaded;
/** 받다가 끊긴 것은 기억하지 않는다. 다음에 열 때 다시 받고, 다른 메뉴로 가는 것도 막지 않는다. */
const load = () => (loaded ??= import('./community/index.jsx').catch(error => {
  loaded = undefined;
  throw error;
}));

/** 화면을 옮길 때마다 부른다. 채팅처럼 계속 새로 고치던 화면을 멈춘다. */
export const leaveCommunity = async () => {
  (await loaded?.catch(() => null))?.unmount();
};

export async function showCommunity(app, html, name, entry) {
  const pageScroll = name === 'friends' && ['finder', 'profile'].includes(entry) ? ' community-panel--page-scroll' : '';
  app.innerHTML = `${html}<div class="community-panel${pageScroll}">${loading()}</div>`;
  const panel = app.querySelector('.community-panel');
  try {
    const { mount } = await load();
    if (!panel.isConnected) return; // 그사이 다른 메뉴로 옮겼다
    mount(panel, name, entry);
  } catch (e) {
    panel.innerHTML = failed(e);
  }
}
