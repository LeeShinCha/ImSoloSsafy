// 구현점 2(친구) · 3(사연) · 4(게시판) 화면 묶음. 아래 탭 하나마다 자기 스택(./Stack)을 가진다.
import { useState } from 'react';
import { View } from 'react-native';

import { BoardHome } from '../screens/board/BoardHome';
import { MyBoard } from '../screens/board/MyBoard';
import { PostDetail } from '../screens/board/PostDetail';
import { PostWrite } from '../screens/board/PostWrite';
import { CaseCoaching } from '../screens/cases/CaseCoaching';
import { CaseHome } from '../screens/cases/CaseHome';
import { CasePublish } from '../screens/cases/CasePublish';
import { CaseQuestions } from '../screens/cases/CaseQuestions';
import { CaseResult } from '../screens/cases/CaseResult';
import { CaseSafety } from '../screens/cases/CaseSafety';
import { CaseWrite } from '../screens/cases/CaseWrite';
import { PublicDetail } from '../screens/cases/PublicDetail';
import { PublicFeed } from '../screens/cases/PublicFeed';
import { Chat } from '../screens/friends/Chat';
import { FriendDetail } from '../screens/friends/FriendDetail';
import { FriendHome } from '../screens/friends/FriendHome';
import { FriendProfileEdit } from '../screens/friends/FriendProfileEdit';
import { GatheringCreate, GatheringDetail } from '../screens/friends/Gathering';
import { IntroManage } from '../screens/friends/IntroManage';
import { IntroWrite } from '../screens/friends/IntroWrite';
import { Stack } from './Stack';
import { Chip, s } from './ui/kit';

const SCREENS = {
  // 구현점 2 — 친구
  FriendHome: () => <FriendHome />,
  FriendProfileEdit: () => <FriendProfileEdit />,
  FriendDetail: ({ params }: { params: any }) => <FriendDetail params={params} />,
  Chat: ({ params }: { params: any }) => <Chat params={params} />,
  IntroWrite: ({ params }: { params: any }) => <IntroWrite params={params} />,
  IntroManage: () => <IntroManage />,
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
  FriendProfileEdit: '내 친구 프로필', FriendDetail: '친구 프로필', Chat: '대화', IntroWrite: '친구 소개 쓰기', IntroManage: '내 친구 소개',
  GatheringDetail: '지금 친구 구함', GatheringCreate: '모집 글 쓰기', PostDetail: '게시글', PostWrite: '글쓰기', MyBoard: '내 활동',
  CaseWrite: '사연 쓰기', CaseQuestions: '추가 질문', CaseSafety: '안전 안내', CaseResult: '분석 결과',
  CaseCoaching: '코칭', CasePublish: '공개 신청', PublicDetail: '투표',
};

export function FriendsSection() {
  return <Stack key="friends" initial={{ name: 'FriendHome' }} screens={SCREENS} titles={TITLES} />;
}

export function BoardSection() {
  return <Stack key="board" initial={{ name: 'BoardHome' }} screens={SCREENS} titles={TITLES} />;
}

/** 사연: 내 사연 / 사연 투표 두 갈래. */
export function CasesSection() {
  const [part, setPart] = useState<'mine' | 'vote'>('mine');
  return (
    <View style={{ flex: 1 }}>
      <View style={[s.row, { justifyContent: 'center', padding: 8, gap: 16 }]}>
        <Chip label="내 사연" selected={part === 'mine'} onPress={() => setPart('mine')} testID="tab-mine" />
        <Chip label="사연 투표" selected={part === 'vote'} onPress={() => setPart('vote')} testID="tab-vote" />
      </View>
      <View style={{ flex: 1 }}>
        <Stack key={part} initial={{ name: part === 'mine' ? 'CaseHome' : 'PublicFeed' }} screens={SCREENS} titles={TITLES} />
      </View>
    </View>
  );
}
