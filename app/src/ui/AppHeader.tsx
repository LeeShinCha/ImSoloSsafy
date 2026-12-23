import { useEffect, useState } from 'react';
import { AppState, Pressable, StyleSheet, Text, View } from 'react-native';

import { listNotifications, NOTIFICATION_LIMIT } from '../api/notifications';
import { useNav } from '../nav';
import { color } from './theme';

/** 탭 화면 위의 머리줄: 홈·알림·내 정보. */
export function AppHeader() {
  const nav = useNav();
  const { tab } = nav;
  const [unread, setUnread] = useState(0);
  // 화면에 나타날 때, 탭이 바뀔 때, 앱이 다시 앞으로 올 때 센다
  useEffect(() => {
    let alive = true;
    const count = () =>
      listNotifications().then(
        list => alive && setUnread(list.filter(n => !n.read_at).length),
        () => alive && setUnread(0), // 실패하면 수만 뺀다
      );
    count();
    const sub = AppState.addEventListener('change', state => {
      if (state === 'active') {
        count();
      }
    });
    return () => {
      alive = false;
      sub.remove();
    };
  }, [tab]);
  const badge = unread >= NOTIFICATION_LIMIT ? `${NOTIFICATION_LIMIT}+` : unread ? String(unread) : '';
  const badgeLabel = unread >= NOTIFICATION_LIMIT ? `${NOTIFICATION_LIMIT}개 이상` : `${unread}개`;

  return (
    <View style={styles.bar}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="나는 쏠로싸피, 홈으로"
        onPress={() => nav.setTab('home')}
        style={touch}
      >
        <Text style={styles.name}>나는 쏠로싸피</Text>
      </Pressable>
      <View style={styles.right}>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel={badge ? `알림, 안 읽은 알림 ${badgeLabel}` : '알림'}
          onPress={() => nav.push({ name: 'notifications' })}
          style={touch}
        >
          <Text style={[styles.text, !!badge && styles.on]}>{badge ? `알림 ${badge}` : '알림'}</Text>
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="내 정보"
          accessibilityState={{ selected: tab === 'me' }}
          onPress={() => nav.setTab('me')}
          style={touch}
        >
          <Text style={[styles.text, tab === 'me' && styles.on]}>내 정보</Text>
        </Pressable>
      </View>
    </View>
  );
}

const touch = ({ pressed }: { pressed: boolean }) => [styles.button, pressed && styles.pressed];

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingHorizontal: 12,
    paddingVertical: 4,
    backgroundColor: color.card,
  },
  right: { flexDirection: 'row', gap: 4 },
  button: { minHeight: 44, minWidth: 44, justifyContent: 'center', alignItems: 'center', paddingHorizontal: 8 },
  pressed: { borderRadius: 12, backgroundColor: color.chip },
  name: { fontSize: 18, fontWeight: '800', letterSpacing: -0.7, color: color.ink },
  text: { fontSize: 15, fontWeight: '600', color: color.sub },
  on: { color: color.likeText, fontWeight: '800' },
});
