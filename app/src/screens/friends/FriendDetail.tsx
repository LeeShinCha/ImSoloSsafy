// 추천 카드 상세: 친구 신청 / 친구 소개 쓰기 / 차단 / 신고
import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { friendsApi, safetyApi } from '../../api/friends';
import { useNav } from '../../community/Stack';
import { askReport } from '../../community/ui/report';
import { Button, Chip, ErrorText, Field, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { FriendCardView } from './FriendHome';

export function FriendDetail({ params }: { params: { userId: string } }) {
  const nav = useNav();
  const { data: d, error, reload } = useLoad(() => friendsApi.detail(params.userId), [params.userId]);
  const [activity, setActivity] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [err, setErr] = useState<string | null>(null);
  if (!d) {
    return error ? <View style={s.pad}><ErrorText message={error} /></View> : <Loading />;
  }
  const rel = d.relation;
  return (
    <ScrollView contentContainerStyle={s.pad}>
      {d.title ? <Text style={s.h1}>{d.title}</Text> : null}
      <FriendCardView c={d} listing />
      {d.common_interests.length ? <Text style={s.body}>둘 다 좋아해요: {d.common_interests.join(', ')}</Text> : null}

      {rel.is_friend ? (
        <>
          <Button title="대화하기" onPress={() => nav.push('Chat', { userId: d.user_id, name: d.display_name })} />
          <Button title="친구 소개 쓰기" kind="ghost" onPress={() => nav.push('IntroWrite', { userId: d.user_id, name: d.display_name })} />
        </>
      ) : rel.request_sent ? (
        <Text style={s.sub}>친구 신청을 보냈어요. 상대가 수락하면 대화할 수 있어요.</Text>
      ) : rel.request_received ? (
        <Text style={s.sub}>이 사람이 친구 신청을 보냈어요. ‘받은 신청’에서 수락할 수 있어요.</Text>
      ) : (
        <View style={{ gap: 8 }}>
          <Text style={s.label}>무엇을 같이 할까요?</Text>
          <View style={s.wrap}>
            {d.activities.map(a => <Chip key={a.code} label={a.label} selected={activity === a.code} onPress={() => setActivity(a.code)} />)}
          </View>
          <Field label="한마디 (선택)" value={message} onChangeText={setMessage} maxLength={100} />
          <Button title="친구 신청" kind="love" disabled={!activity} testID="send-request"
            onPress={() => act(() => friendsApi.request(d.user_id, activity!, message || undefined), setErr, reload)} />
        </View>
      )}
      <ErrorText message={err} />
      <View style={[s.row, { justifyContent: 'flex-end' }]}>
        <Button title="신고" kind="quiet" onPress={() => askReport('FRIEND_PROFILE', d.user_id)} />
        <Button title="차단" kind="quiet"
          onPress={() => Alert.alert('차단할까요?', '서로 추천·채팅·소개에서 보이지 않고, 친구 관계도 끝나요.', [
            { text: '취소', style: 'cancel' },
            { text: '차단', style: 'destructive', onPress: () => act(() => safetyApi.block(d.user_id), setErr, nav.pop) },
          ])} />
      </View>
    </ScrollView>
  );
}
