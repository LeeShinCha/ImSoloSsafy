// 구현점 2·3·4: 팀원들이 앱에 만든 화면(app/src/screens/{friends,cases,board})을 고치지 않고 그대로 웹에 띄운다.
// GitHub에서 그 코드를 새로 받으면 다시 묶기만 하면 웹에도 반영된다. 테마 색은 build.mjs가 묶을 때 바꾼다.
import { createRoot } from 'react-dom/client';

import { friendsApi } from '../../../app/src/api/friends';
import { setOnAuthLost } from '../../../app/src/api/client';
import { tokens as appTokens } from '../../../app/src/api/tokens';
import { BoardSection, CasesSection, FriendsSection } from '../../../app/src/community/Section';
import { authLost, tokens } from '../api.js';
import { DocumentScroll } from './react-native.js';

appTokens.use({ get: async () => tokens.get(), set: async pair => tokens.set(pair), clear: async () => tokens.clear() });
setOnAuthLost(authLost);

// 친구 프로필이 아직 없으면 서버가 404를 주고, 프로필 화면은 오류만 보여 줘서 처음 온 사람이 만들 수 없다.
// 비어 있고 공개되지 않은 프로필을 먼저 만들어 둔다. (구현점 2 화면이 고쳐지면 지워도 된다)
const myFriendProfile = friendsApi.me;
friendsApi.me = () => myFriendProfile().catch(e => (e?.status === 404 ? friendsApi.saveMe({}) : Promise.reject(e)));

async function demoSamples(path) {
  try {
    const response = await fetch(path);
    if (response.ok && response.headers.get('Content-Type')?.includes('application/json')) {
      const samples = await response.json();
      if (Array.isArray(samples)) return samples;
    }
  } catch {
    // 운영 서버에는 시연 경로가 없다.
  }
  return [];
}

friendsApi.demoIntros = () => demoSamples('/demo/friend-intro-samples');
friendsApi.demoFriends = () => demoSamples('/demo/finder-samples');

const SECTIONS = {
  friends: entry => (
    <FriendsSection entry={entry}
      onExit={entry ? () => { location.hash = entry === 'profile' ? 'me' : 'ssagaeting'; } : undefined} />
  ),
  cases: () => <CasesSection />,
  board: entry => <BoardSection postId={entry} postsOnly />,
};

let root;
export function mount(element, name, entry) {
  unmount();
  root = createRoot(element);
  // 목록과 글은 칸 안에서 따로 스크롤하지 않고 페이지와 함께 움직인다. 대화 화면만 칸 안에서 스크롤한다(flow.css)
  root.render(<DocumentScroll.Provider value={entry !== 'blind'}>{SECTIONS[name](entry)}</DocumentScroll.Provider>);
}
export function unmount() {
  root?.unmount();
  root = undefined;
}
