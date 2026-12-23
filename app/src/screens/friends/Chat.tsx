// 친구 1:1 채팅 + 실명 공개 (서로 3번 이상 대화하면 묻고, 둘 다 동의해야 공개)
import { useCallback, useEffect, useState } from 'react';
import { Alert, FlatList, Pressable, Text, TextInput, View } from 'react-native';

import { friendsApi, safetyApi } from '../../api/friends';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { askReport } from '../../community/ui/report';
import { Button, Card, color, ErrorText, s } from '../../community/ui/kit';
import { act, errMsg } from '../../community/ui/useLoad';

export function Chat({ params }: { params: { userId: string; name: string } }) {
  const nav = useNav();
  const { userId } = params;
  const [messages, setMessages] = useState<S['FriendMessageOut'][]>([]);
  const [reveal, setReveal] = useState<S['RevealOut'] | null>(null);
  const [contact, setContact] = useState<S['ContactOut'] | null>(null);
  const [text, setText] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [list, rv] = await Promise.all([friendsApi.messages(userId), friendsApi.reveal(userId)]);
      setMessages(list);
      setReveal(rv);
      if (rv.revealed) {
        setContact(await friendsApi.contact(userId));
      }
      if (list.some(m => !m.mine && !m.read_at)) {
        await friendsApi.read(userId);
      }
    } catch (e) {
      setErr(errMsg(e));
    }
  }, [userId]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 5000); // 실시간 소켓은 팀 공통 인프라가 생기면 교체
    return () => clearInterval(t);
  }, [refresh]);

  const send = () =>
    act(async () => {
      const m = await friendsApi.send(userId, text.trim());
      setText('');
      setMessages(list => [m, ...list]);
      setReveal(await friendsApi.reveal(userId));
    }, setErr);

  return (
    <View style={s.screen}>
      <View style={[s.pad, { paddingBottom: 0 }]}>
        <Text style={s.h1}>{contact?.real_name ?? params.name}</Text>
        {contact?.contact_note ? <Text style={s.sub}>연락 수단: {contact.contact_note}</Text> : null}
        {reveal?.ask && !reveal.agreed ? (
          <Card testID="reveal-ask">
            <Text style={s.h2}>서로 실명을 공개할까요?</Text>
            <Text style={s.sub}>둘 다 동의해야 공개돼요. 상대가 동의했는지는 공개되기 전까지 알 수 없어요.</Text>
            <Button title="실명 공개에 동의" testID="reveal-agree"
              onPress={() => act(async () => setReveal(await friendsApi.agreeReveal(userId)), setErr, refresh)} />
          </Card>
        ) : null}
        {reveal?.agreed && !reveal.revealed ? <Text style={s.sub} testID="reveal-wait">상대가 동의하면 실명이 공개돼요</Text> : null}
        <ErrorText message={err} />
      </View>
      <FlatList
        inverted
        data={messages}
        keyExtractor={m => String(m.id)}
        contentContainerStyle={s.pad}
        renderItem={({ item: m }) => (
          <Pressable onLongPress={m.mine ? undefined : () => askReport('FRIEND_CHAT', m.id)}
            style={{ alignSelf: m.mine ? 'flex-end' : 'flex-start', maxWidth: '80%' }}>
            <Text style={[s.body, { paddingVertical: 10, paddingHorizontal: 15, borderRadius: 20, [m.mine ? 'borderBottomRightRadius' : 'borderBottomLeftRadius']: 5, backgroundColor: m.mine ? color.petal : color.chip, color: color.text }]}>
              {m.body}
            </Text>
          </Pressable>
        )}
      />
      <View style={[s.row, { paddingVertical: 12, paddingHorizontal: 20 }]}>
        <TextInput placeholderTextColor={color.sub} accessibilityLabel="메시지" style={[s.input, { flex: 1 }]} value={text} onChangeText={setText} maxLength={500} placeholder="메시지" testID="chat-input" />
        <Button title="보내기" disabled={!text.trim()} onPress={send} testID="chat-send" />
      </View>
      <View style={[s.row, { justifyContent: 'flex-end', paddingHorizontal: 20, paddingBottom: 8 }]}>
        <Text style={[s.sub, { flex: 1 }]}>메시지를 길게 누르면 신고할 수 있어요</Text>
        <Button title="친구 끊기" kind="quiet"
          onPress={() => Alert.alert('친구를 끊을까요?', '대화 내용은 더 이상 볼 수 없어요.', [
            { text: '취소', style: 'cancel' },
            { text: '끊기', style: 'destructive', onPress: () => act(() => friendsApi.unfriend(userId), setErr, nav.pop) },
          ])} />
        <Button title="차단" kind="quiet" onPress={() => act(() => safetyApi.block(userId), setErr, nav.pop)} />
      </View>
    </View>
  );
}
