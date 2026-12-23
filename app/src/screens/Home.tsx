import { Pressable, StyleSheet, Text, View } from 'react-native';

import { casesApi } from '../api/cases';
import { api, unwrap } from '../api/client';
import { useNav, type Tab } from '../nav';
import { useLoad } from '../ui/hooks';
import { Body, Card, Go, List, Screen, Title } from '../ui/kit';
import { color } from '../ui/theme';
import { featureNameFrom } from './cases/branding';

// 누구인지 모르는 사람 셋. 홈에서는 추천을 부르지 않으므로 실제 얼굴 대신 그린다
const CROWD: [string, number][] = [['#F49AB4', 84], [color.like, 108], ['#F49AB3', 84]];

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
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="오늘의 추천 보기"
        onPress={() => nav.setTab('feed')}
        style={({ pressed }) => [styles.today, pressed && styles.pressed]}
      >
        <View aria-hidden style={styles.crowd}>
          {CROWD.map(([tone, size], i) => (
            <View key={tone} style={[styles.someone, i > 0 && styles.next, { width: size, height: size * 1.12, backgroundColor: tone }]}>
              <View style={[styles.head, { width: size * 0.4, height: size * 0.4, marginTop: size * 0.24 }]} />
              <View style={[styles.body, { width: size * 0.8, height: size * 0.8 }]} />
            </View>
          ))}
        </View>
        <Text style={styles.todayTitle}>오늘은 누가 와 있을까요</Text>
        <Text style={styles.todayText}>추천 보러 가기</Text>
      </Pressable>
      <List>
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
            <Go />
          </Pressable>
        ))}
      </List>
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { minHeight: 88, flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, borderBottomWidth: 1, borderColor: color.line },
  pressed: { opacity: 0.55 },
  today: { alignItems: 'center', paddingTop: 28, paddingBottom: 22, borderRadius: 28, backgroundColor: color.likeSoft },
  crowd: { flexDirection: 'row', alignItems: 'flex-end', marginBottom: 18 },
  someone: { alignItems: 'center', overflow: 'hidden', borderRadius: 24, borderWidth: 3, borderColor: color.likeSoft },
  next: { marginLeft: -14 },
  head: { borderRadius: 99, backgroundColor: '#FFFFFF' },
  body: { marginTop: 5, borderRadius: 99, backgroundColor: '#FFFFFF' },
  todayTitle: { fontSize: 22, lineHeight: 30, fontWeight: '800', letterSpacing: -0.8, color: color.ink },
  todayText: { fontSize: 16, lineHeight: 24, fontWeight: '700', color: color.likeText },
  words: { flex: 1, minWidth: 0, gap: 3 },
  text: { fontSize: 15, lineHeight: 22, color: color.sub },
});
