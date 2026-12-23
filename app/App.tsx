/**
 * 나는 쏠로싸피 앱. 로그인 여부에 따라 로그인 화면 또는 탭 화면을 보여 준다.
 *
 * @format
 */

import { useCallback, useEffect, useState } from 'react';
import { Pressable, StatusBar, StyleSheet, Text, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

import { setOnAuthLost } from './src/api/client';
import { secureStore } from './src/api/secureStore';
import { tokens } from './src/api/tokens';
import {
  BoardSection,
  CasesSection,
  FriendsSection,
} from './src/community/Section';
import { NavProvider, useNav, type Tab } from './src/nav';
import { Dealbreakers } from './src/screens/Dealbreakers';
import { FeedScreen } from './src/screens/Feed';
import { Home } from './src/screens/Home';
import { Join } from './src/screens/Join';
import { Login } from './src/screens/Login';
import { LoveResult } from './src/screens/LoveResult';
import { LoveTest } from './src/screens/LoveTest';
import { Manual } from './src/screens/Manual';
import { MatchDetail, Matches, SentLikes } from './src/screens/Matches';
import { Me } from './src/screens/Me';
import { Notifications } from './src/screens/Notifications';
import { Preferences } from './src/screens/Preferences';
import { Priorities } from './src/screens/Priorities';
import { Profile } from './src/screens/Profile';
import { Balance, Daily } from './src/screens/Questions';
import { Report } from './src/screens/Report';
import { Tests } from './src/screens/Tests';
import { Traits } from './src/screens/Traits';
import { ValueStats } from './src/screens/ValueStats';
import { ValueTest } from './src/screens/ValueTest';
import { AppHeader } from './src/ui/AppHeader';
import { color } from './src/ui/theme';

tokens.use(secureStore);

const TABS: [Tab, string][] = [
  ['home', '홈'],
  ['tests', '테스트'],
  ['feed', '추천'],
  ['matches', '매칭'],
  ['friends', '친구'],
  ['board', '게시판'],
  ['cases', '사연'],
];

export default function App() {
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const signOut = useCallback(() => setSignedIn(false), []);
  useEffect(() => {
    setOnAuthLost(signOut);
    tokens.get().then(pair => setSignedIn(pair !== null));
  }, [signOut]);

  return (
    <SafeAreaProvider>
      <StatusBar barStyle="dark-content" />
      <SafeAreaView style={styles.root}>
        {signedIn === false && <Login onDone={() => setSignedIn(true)} />}
        {signedIn && (
          <NavProvider>
            <Main onSignedOut={signOut} />
          </NavProvider>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

function Main({ onSignedOut }: { onSignedOut: () => void }) {
  const { route, tab, setTab } = useNav();
  switch (route.name) {
    case 'loveTest':
      return (
        <LoveTest key={route.perspective} perspective={route.perspective} />
      );
    case 'loveResult':
      return <LoveResult />;
    case 'valueTest':
      return <ValueTest />;
    case 'valueStats':
      return <ValueStats />;
    case 'join':
      return <Join />;
    case 'profile':
      return <Profile />;
    case 'traits':
      return <Traits />;
    case 'preferences':
      return <Preferences />;
    case 'dealbreakers':
      return <Dealbreakers />;
    case 'match':
      return <MatchDetail matchId={route.matchId} />;
    case 'sentLikes':
      return <SentLikes />;
    case 'report':
      return <Report matchId={route.matchId} />;
    case 'daily':
      return <Daily />;
    case 'balance':
      return <Balance />;
    case 'priorities':
      return <Priorities />;
    case 'manual':
      return <Manual />;
    case 'notifications':
      return <Notifications />;
    case 'tabs':
      return (
        <>
          <AppHeader />
          <View style={styles.flex}>
            {tab === 'home' && <Home />}
            {tab === 'tests' && <Tests />}
            {tab === 'feed' && <FeedScreen />}
            {tab === 'matches' && <Matches />}
            {tab === 'friends' && <FriendsSection />}
            {tab === 'board' && <BoardSection />}
            {tab === 'cases' && <CasesSection />}
            {tab === 'me' && <Me onSignedOut={onSignedOut} />}
          </View>
          <View accessibilityRole="tablist" style={styles.tabs}>
            {TABS.map(([key, label]) => (
              <Pressable
                key={key}
                accessibilityRole="tab"
                accessibilityLabel={label}
                accessibilityState={{ selected: tab === key }}
                onPress={() => setTab(key)}
                style={[styles.tab, tab === key && styles.tabHere]}
              >
                <Text style={[styles.tabText, tab === key && styles.tabOn]}>
                  {label}
                </Text>
              </Pressable>
            ))}
          </View>
        </>
      );
  }
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: color.bg },
  flex: { flex: 1 },
  tabs: {
    flexDirection: 'row',
    borderTopWidth: 1,
    borderColor: color.line,
    backgroundColor: color.card,
  },
  tab: {
    flex: 1,
    minHeight: 56,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: -1,
    borderTopWidth: 2.5,
    borderColor: 'transparent',
  },
  tabHere: { borderColor: color.like },
  tabText: { fontSize: 14, fontWeight: '500', letterSpacing: -0.4, color: color.sub },
  tabOn: { color: color.ink, fontWeight: '800' },
});
