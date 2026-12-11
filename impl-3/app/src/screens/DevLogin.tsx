// 임시 로그인: `python manage.py dev_seed` 가 출력한 토큰을 붙여 넣는다.
// 팀 공통 로그인(SSAFY 이메일 OTP)이 붙으면 이 화면을 지운다.
import { useState } from 'react';
import { View, Text } from 'react-native';

import { tokens } from '../api/tokens';
import { Button, Field, s } from '../ui/kit';

export function DevLogin({ onDone }: { onDone: () => void }) {
  const [token, setToken] = useState('');
  if (!__DEV__) {
    return null; // 개발 빌드에서만 쓴다. 배포 빌드는 팀 공통 로그인을 쓴다
  }
  return (
    <View style={[s.screen, s.pad, { justifyContent: 'center' }]}>
      <Text style={s.h1}>나는 쏠로싸피 · 구현점 3 개발용</Text>
      <Field label="개발 토큰" value={token} onChangeText={setToken} autoCapitalize="none" secureTextEntry autoCorrect={false} testID="dev-token"
        hint="backend 에서 python manage.py dev_seed 로 받은 토큰" />
      <Button title="들어가기" disabled={!token.trim()} testID="dev-login"
        onPress={async () => { await tokens.set({ access: token.trim(), refresh: '' }); onDone(); }} />
    </View>
  );
}
