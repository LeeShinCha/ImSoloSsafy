import { Pressable, StyleSheet, Text, View } from 'react-native';

import { casesApi } from '../api/cases';
import { api, unwrap } from '../api/client';
import { useNav, type Tab } from '../nav';
import { useLoad } from '../ui/hooks';
import { Body, Card, Screen, Title } from '../ui/kit';
import { color } from '../ui/theme';
import { featureNameFrom } from './cases/branding';

// 홈은 조회만 해도 흔적이 남는 API(추천 등)를 부르지 않는다
const loadConfig = () => casesApi.config();
const loadStatus = () => unwrap(api.GET('/api/v1/service-status'));

export function Home() {
  const nav = useNav();
  // 둘 중 하나가 실패해도 카드는 그대로 보인다
  const config = useLoad(loadConfig).data;
  const status = useLoad(loadStatus).data;
  const banner = status?.banner;
  const cards: [Tab, string, string][] = [
    ['tests', '연애', '내 성향을 알아보고 이상형을 찾아보세요.'],
    ['friends', '친구', '관심사가 맞는 친구를 만나 보세요.'],
    ['cases', featureNameFrom(config), '관계를 돌아보고 서로의 입장을 이해해 보세요.'],
    ['board', '게시판', '익명으로 이야기를 나눠 보세요.'],
  ];

  // 종료 뒤에는 서버가 배너를 주지 않고 모든 기능을 막는다
  if (status?.phase === 'ENDED' || status?.phase === 'PURGE') {
    return (
      <Screen title="서비스가 종료되었어요">
        <Card>
          <Body>그동안 함께해 주셔서 고마워요. 개인정보는 종료 안내에 따라 모두 파기돼요.</Body>
        </Card>
      </Screen>
    );
  }

  return (
    <Screen title="오늘은 무엇을 해 볼까요?">
      {!!banner && (
        <Card>
          <Body>{banner}</Body>
        </Card>
      )}
      {cards.map(([tab, title, text]) => (
        <Pressable
          key={tab}
          accessibilityRole="button"
          accessibilityLabel={`${title}, ${text}`}
          onPress={() => nav.setTab(tab)}
          style={({ pressed }) => [styles.card, pressed && styles.pressed]}
        >
          <View style={styles.words}>
            <Title>{title}</Title>
            <Text style={styles.text}>{text}</Text>
          </View>
          <Text aria-hidden style={styles.go}>›</Text>
        </Pressable>
      ))}
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { minHeight: 88, flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16, borderRadius: 16, backgroundColor: color.card },
  pressed: { backgroundColor: color.primarySoft },
  words: { flex: 1, minWidth: 0, gap: 6 },
  go: { fontSize: 22, lineHeight: 26, color: color.sub },
  text: { fontSize: 15, lineHeight: 22, color: color.sub },
});
