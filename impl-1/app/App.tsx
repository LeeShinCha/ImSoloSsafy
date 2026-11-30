/**
 * 나는 쏠로싸피 앱 (M0 뼈대). 서버 연결만 확인한다.
 * 화면·내비게이션은 M1(T-06 로그인)부터 붙인다.
 *
 * @format
 */

import { useEffect, useState } from 'react';
import { StatusBar, StyleSheet, Text, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { ApiError, fetchHealth } from './src/api/client';

type State = { kind: 'loading' } | { kind: 'ok' } | { kind: 'error'; message: string };

export default function App() {
  const [state, setState] = useState<State>({ kind: 'loading' });

  useEffect(() => {
    fetchHealth()
      .then(() => setState({ kind: 'ok' }))
      .catch((e: unknown) =>
        setState({
          kind: 'error',
          message: e instanceof ApiError ? e.body.message : '서버에 연결할 수 없습니다',
        }),
      );
  }, []);

  return (
    <SafeAreaProvider>
      <StatusBar barStyle="dark-content" />
      <View style={styles.container}>
        <Text style={styles.title}>나는 쏠로싸피</Text>
        <Text testID="server-status">
          {state.kind === 'loading' && '서버 확인 중…'}
          {state.kind === 'ok' && '서버 연결됨'}
          {state.kind === 'error' && state.message}
        </Text>
      </View>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12 },
  title: { fontSize: 24, fontWeight: '700' },
});
