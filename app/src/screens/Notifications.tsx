import { useEffect, useRef } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from 'react-native';

import { listNotifications, markRead, type AppNotification } from '../api/notifications';
import { useNav } from '../nav';
import { targetOf } from '../navigation/notificationTargets';
import { useAction, useLoad } from '../ui/hooks';
import { Button, ErrorText, Hint, Screen } from '../ui/kit';
import { color } from '../ui/theme';

const timeOf = (iso: string) => {
  const d = new Date(iso);
  const minute = String(d.getMinutes()).padStart(2, '0');
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${d.getHours()}:${minute}`;
};

export function Notifications() {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad(listNotifications);
  const action = useAction();
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  const setRead = (ids: number[] | null) =>
    setData(list =>
      list && list.map(n => (ids && !ids.includes(n.id) ? n : { ...n, read_at: n.read_at ?? new Date().toISOString() })),
    );
  const open = (note: AppNotification) =>
    action.run(async () => {
      if (!note.read_at) {
        // 읽음 표시에 실패해도 이동은 한다
        await markRead([note.id]).then(() => setRead([note.id]), () => {});
      }
      const { tab, matchId } = targetOf(note.kind, note.ref_id);
      if (!tab || !alive.current) {
        return; // 갈 곳이 없거나 그사이 화면을 떠났다
      }
      nav.home(tab);
      if (matchId) {
        nav.push({ name: 'match', matchId });
      }
    });
  const readAll = () =>
    action.run(async () => {
      await markRead(null);
      setRead(null);
    });

  return (
    <Screen title="알림" onBack={nav.back}>
      {!data && !error && <ActivityIndicator accessibilityLabel="불러오는 중" color={color.primary} />}
      {!data && error && (
        <>
          <ErrorText>알림을 불러오지 못했어요.</ErrorText>
          <Button label="다시 불러오기" tone="plain" onPress={reload} />
        </>
      )}
      {data?.length === 0 && <Hint>아직 받은 알림이 없어요.</Hint>}
      {data?.some(n => !n.read_at) && (
        <Button label="모두 읽음" tone="plain" disabled={action.busy} onPress={readAll} />
      )}
      <ErrorText>{action.error}</ErrorText>
      {data?.map(n => {
        const { title, tab } = targetOf(n.kind, n.ref_id);
        const time = timeOf(n.created_at);
        return (
          <Pressable
            key={n.id}
            accessibilityRole="button"
            accessibilityLabel={`${title}, ${time}${n.read_at ? '' : ', 안 읽음'}`}
            onPress={() => open(n)}
            style={({ pressed }) => [styles.row, !n.read_at && styles.unread, pressed && styles.pressed]}
          >
            <View style={styles.words}>
              <Text style={[styles.title, !n.read_at && styles.bold]}>{title}</Text>
              <Text style={styles.time}>
                {time}
                {!n.read_at && <Text style={styles.mark}> · 안 읽음</Text>}
              </Text>
            </View>
            {/* 눌러서 갈 곳이 있는 알림에만 붙인다 */}
            {tab && <Text aria-hidden style={styles.go}>›</Text>}
          </Pressable>
        );
      })}
      {!!data?.length && <Hint>최근 50개까지 보여요</Hint>}
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { minHeight: 56, flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16, borderRadius: 12, borderWidth: 1, borderColor: color.card, backgroundColor: color.card },
  unread: { borderColor: color.primarySoft, backgroundColor: color.primarySoft },
  pressed: { borderColor: color.primary },
  words: { flex: 1, minWidth: 0, gap: 4 },
  go: { fontSize: 22, lineHeight: 26, color: color.sub },
  title: { fontSize: 16, lineHeight: 24, color: color.ink },
  bold: { fontWeight: '700' },
  time: { fontSize: 14, color: color.sub },
  mark: { color: color.primary, fontWeight: '700' },
});
