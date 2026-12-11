/**
 * 나는 쏠로싸피 앱 — 구현점 3(AI 연인 관계 분석) 화면.
 * 팀 앱에 합칠 때는 src/screens/cases 와 src/api/cases.ts, src/ui/{poll.ts,Disclaimer.tsx} 를 옮기면 된다.
 *
 * @format
 */

import { useEffect, useState } from 'react';
import { StatusBar, Text, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { setOnAuthLost } from './src/api/client';
import { tokens } from './src/api/tokens';
import { Stack } from './src/nav/Stack';
import { DevLogin } from './src/screens/DevLogin';
import { CaseCoaching } from './src/screens/cases/CaseCoaching';
import { CaseHome } from './src/screens/cases/CaseHome';
import { CasePublish } from './src/screens/cases/CasePublish';
import { CaseQuestions } from './src/screens/cases/CaseQuestions';
import { CaseResult } from './src/screens/cases/CaseResult';
import { CaseSafety } from './src/screens/cases/CaseSafety';
import { CaseWrite } from './src/screens/cases/CaseWrite';
import { PublicDetail } from './src/screens/cases/PublicDetail';
import { PublicFeed } from './src/screens/cases/PublicFeed';
import { Chip, s } from './src/ui/kit';

const SCREENS = {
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
  CaseWrite: '사연 쓰기', CaseQuestions: '추가 질문', CaseSafety: '안전 안내', CaseResult: '분석 결과',
  CaseCoaching: '코칭', CasePublish: '공개 신청', PublicDetail: '투표',
};

export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [tab, setTab] = useState<'mine' | 'vote'>('mine');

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
              {tab === 'mine' ? (
                <Stack key="mine" initial={{ name: 'CaseHome' }} screens={SCREENS} titles={TITLES} />
              ) : (
                <Stack key="vote" initial={{ name: 'PublicFeed' }} screens={SCREENS} titles={TITLES} />
              )}
            </View>
            <View style={[s.row, { justifyContent: 'center', padding: 8, gap: 24 }]}>
              <Chip label="내 사연" selected={tab === 'mine'} onPress={() => setTab('mine')} testID="tab-mine" />
              <Chip label="투표" selected={tab === 'vote'} onPress={() => setTab('vote')} testID="tab-vote" />
            </View>
          </>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
