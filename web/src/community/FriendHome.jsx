// 싸개팅의 세 입구와 친구 관리. 기존 앱의 Stack 안에서 열어 상세·채팅·뒤로가기를 유지한다.
import { useState } from 'react';
import { useNav } from '../../../app/src/community/Stack';
import { SearchTab, FriendsTab, InboxTab, GatheringsTab, IntrosTab } from '../../../app/src/screens/friends/FriendHome';

const panes = [
  ['search', '추천', SearchTab],
  ['friends', '내 친구', FriendsTab],
  ['inbox', '받은 신청', InboxTab],
  ['gatherings', '모임', GatheringsTab],
];

export function FriendHome() {
  const nav = useNav();
  const [introductions, setIntroductions] = useState(false);
  const [pane, setPane] = useState('search');
  const Content = introductions ? IntrosTab : panes.find(([key]) => key === pane)[2];
  return (
    <section className="friend-hub">
      <div className="friend-actions" role="group" aria-label="싸개팅 메뉴">
        <button aria-pressed={!introductions} onClick={() => { setIntroductions(false); setPane('search'); }}>친구 찾기</button>
        <button aria-pressed={introductions} onClick={() => setIntroductions(true)}>친구 소개</button>
        <button onClick={() => nav.push('Blind')}>5:5 블라인드 소개팅</button>
      </div>
      {!introductions && <div className="friend-tools" role="group" aria-label="친구 찾기">
        {panes.map(([key, label]) =>
          <button key={key} aria-pressed={pane === key} onClick={() => setPane(key)}>{label}</button>)}
        <button onClick={() => nav.push('FriendProfileEdit')}>친구 프로필</button>
      </div>}
      <div className="friend-content"><Content /></div>
    </section>
  );
}
