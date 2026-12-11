/**
 * 나는 쏠로싸피 앱 — 구현점 2(친구)·4(익명 게시판) 화면.
 * 팀 앱에 합칠 때는 src/screens/friends, src/screens/board 와 src/api/{http,friends,board}.ts 를 옮기면 된다.
 *
 * @format
 */

import { useEffect, useState } from 'react';
import { StatusBar, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { setOnAuthLost } from './src/api/client';
import { tokens } from './src/api/tokens';
import { Stack } from './src/nav/Stack';
import { BoardHome } from './src/screens/board/BoardHome';
import { MyBoard } from './src/screens/board/MyBoard';
import { PostDetail } from './src/screens/board/PostDetail';
import { PostWrite } from './src/screens/board/PostWrite';
import { DevLogin } from './src/screens/DevLogin';
import { Chat } from './src/screens/friends/Chat';
import { FriendDetail } from './src/screens/friends/FriendDetail';
import { FriendHome } from './src/screens/friends/FriendHome';
import { FriendProfileEdit } from './src/screens/friends/FriendProfileEdit';
import { GatheringCreate, GatheringDetail } from './src/screens/friends/Gathering';
import { IntroWrite } from './src/screens/friends/IntroWrite';
import { Chip, s } from './src/ui/kit';

const SCREENS = {
  FriendHome: () => <FriendHome />,
  FriendProfileEdit: () => <FriendProfileEdit />,
  FriendDetail: ({ params }: { params: any }) => <FriendDetail params={params} />,
  Chat: ({ params }: { params: any }) => <Chat params={params} />,
  IntroWrite: ({ params }: { params: any }) => <IntroWrite params={params} />,
  GatheringDetail: ({ params }: { params: any }) => <GatheringDetail params={params} />,
  GatheringCreate: () => <GatheringCreate />,
  BoardHome: () => <BoardHome />,
  PostDetail: ({ params }: { params: any }) => <PostDetail params={params} />,
  PostWrite: ({ params }: { params: any }) => <PostWrite params={params} />,
  MyBoard: () => <MyBoard />,
};

const TITLES: Record<string, string> = {
  FriendProfileEdit: '내 친구 프로필', FriendDetail: '친구 프로필', Chat: '대화', IntroWrite: '친구 소개 쓰기',
  GatheringDetail: '지금 친구 구함', GatheringCreate: '모집 글 쓰기', PostDetail: '게시글', PostWrite: '글쓰기', MyBoard: '내 활동',
};

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [tab, setTab] = useState<'friends' | 'board'>('friends');

  useEffect(() => {
    tokens.get().then(t => setAuthed(!!t));
    setOnAuthLost(() => setAuthed(false));
  }, []);

  return (
    <SafeAreaProvider>
      <StatusBar barStyle="dark-content" />
      <SafeAreaView style={s.screen}>
        {authed === false && <DevLogin onDone={() => setAuthed(true)} />}
        {authed && (
          <>
            <View style={{ flex: 1 }}>
              {tab === 'friends' ? (
                <Stack key="friends" initial={{ name: 'FriendHome' }} screens={SCREENS} titles={TITLES} />
              ) : (
                <Stack key="board" initial={{ name: 'BoardHome' }} screens={SCREENS} titles={TITLES} />
              )}
            </View>
            <View style={[s.row, { justifyContent: 'center', padding: 8, gap: 24 }]}>
              <Chip label="친구" selected={tab === 'friends'} onPress={() => setTab('friends')} testID="tab-friends" />
              <Chip label="게시판" selected={tab === 'board'} onPress={() => setTab('board')} testID="tab-board" />
            </View>
          </>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
