/**
 * 나는 쏠로싸피 앱 — 구현점 2(친구)·3(AI 연인 관계 분석)·4(익명 게시판) 화면을 한 앱으로 합쳤다.
 * 아래 탭: 친구 · 게시판 · 내 사연 · 사연 투표.
 *
 * @format
 */

import { useEffect, useState } from 'react';
import { StatusBar, Text, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { setOnAuthLost } from './src/api/client';
import { tokens } from './src/api/tokens';
import { Stack } from './src/nav/Stack';
import { BoardHome } from './src/screens/board/BoardHome';
import { MyBoard } from './src/screens/board/MyBoard';
import { PostDetail } from './src/screens/board/PostDetail';
import { PostWrite } from './src/screens/board/PostWrite';
import { CaseCoaching } from './src/screens/cases/CaseCoaching';
import { CaseHome } from './src/screens/cases/CaseHome';
import { CasePublish } from './src/screens/cases/CasePublish';
import { CaseQuestions } from './src/screens/cases/CaseQuestions';
import { CaseResult } from './src/screens/cases/CaseResult';
import { CaseSafety } from './src/screens/cases/CaseSafety';
import { CaseWrite } from './src/screens/cases/CaseWrite';
import { PublicDetail } from './src/screens/cases/PublicDetail';
import { PublicFeed } from './src/screens/cases/PublicFeed';
import { DevLogin } from './src/screens/DevLogin';
import { Chat } from './src/screens/friends/Chat';
import { FriendDetail } from './src/screens/friends/FriendDetail';
import { FriendHome } from './src/screens/friends/FriendHome';
import { FriendProfileEdit } from './src/screens/friends/FriendProfileEdit';
import { GatheringCreate, GatheringDetail } from './src/screens/friends/Gathering';
import { IntroWrite } from './src/screens/friends/IntroWrite';
import { Chip, s } from './src/ui/kit';

const SCREENS = {
  // 구현점 2 — 친구
  FriendHome: () => <FriendHome />,
  FriendProfileEdit: () => <FriendProfileEdit />,
  FriendDetail: ({ params }: { params: any }) => <FriendDetail params={params} />,
  Chat: ({ params }: { params: any }) => <Chat params={params} />,
  IntroWrite: ({ params }: { params: any }) => <IntroWrite params={params} />,
  GatheringDetail: ({ params }: { params: any }) => <GatheringDetail params={params} />,
  GatheringCreate: () => <GatheringCreate />,
  // 구현점 4 — 익명 게시판
  BoardHome: () => <BoardHome />,
  PostDetail: ({ params }: { params: any }) => <PostDetail params={params} />,
  PostWrite: ({ params }: { params: any }) => <PostWrite params={params} />,
  MyBoard: () => <MyBoard />,
  // 구현점 3 — AI 연인 관계 분석
  CaseHome: () => <CaseHome />,
  CaseWrite: () => <CaseWrite />,
  CaseQuestions: ({ params }: { params: any }) => <CaseQuestions params={params} />,
  CaseSafety: ({ params }: { params: any }) => <CaseSafety params={params} />,
  CaseResult: ({ params }: { params: any }) => <CaseResult params={params} />,
  CaseCoaching: ({ params }: { params: any }) => <CaseCoaching params={params} />,
  CasePublish: ({ params }: { params: any }) => <CasePublish params={params} />,
  PublicFeed: () => <PublicFeed />,
  PublicDetail: ({ params }: { params: any }) => <PublicDetail params={params} />,
};

const TITLES: Record<string, string> = {
  FriendProfileEdit: '내 친구 프로필', FriendDetail: '친구 프로필', Chat: '대화', IntroWrite: '친구 소개 쓰기',
  GatheringDetail: '지금 친구 구함', GatheringCreate: '모집 글 쓰기', PostDetail: '게시글', PostWrite: '글쓰기', MyBoard: '내 활동',
  CaseWrite: '사연 쓰기', CaseQuestions: '추가 질문', CaseSafety: '안전 안내', CaseResult: '분석 결과',
  CaseCoaching: '코칭', CasePublish: '공개 신청', PublicDetail: '투표',
};

type Tab = 'friends' | 'board' | 'mine' | 'vote';
const TAB_HOME: Record<Tab, string> = { friends: 'FriendHome', board: 'BoardHome', mine: 'CaseHome', vote: 'PublicFeed' };
const TAB_LABEL: Record<Tab, string> = { friends: '친구', board: '게시판', mine: '내 사연', vote: '사연 투표' };

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [tab, setTab] = useState<Tab>('friends');

  useEffect(() => {
    tokens.get().then(t => setAuthed(!!t));
    setOnAuthLost(() => setAuthed(false));
  }, []);

  return (
    <SafeAreaProvider>
      <StatusBar barStyle="dark-content" />
      <SafeAreaView style={s.screen}>
        {authed === false && (__DEV__ ? <DevLogin onDone={() => setAuthed(true)} /> : <Text style={s.empty}>로그인이 필요해요. 팀 공통 로그인으로 들어와 주세요.</Text>)}
        {authed && (
          <>
            <View style={{ flex: 1 }}>
              <Stack key={tab} initial={{ name: TAB_HOME[tab] }} screens={SCREENS} titles={TITLES} />
            </View>
            <View style={[s.row, { justifyContent: 'center', padding: 8, gap: 16 }]}>
              {(Object.keys(TAB_HOME) as Tab[]).map(t => (
                <Chip key={t} label={TAB_LABEL[t]} selected={tab === t} onPress={() => setTab(t)} testID={`tab-${t}`} />
              ))}
            </View>
          </>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
