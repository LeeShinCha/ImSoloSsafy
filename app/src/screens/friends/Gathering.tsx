// 지금 친구 구함: 모집 글 상세·신청·호스트 확정 / 모집 글 쓰기
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { askReport } from '../../community/ui/report';
import { Button, Card, Chip, ErrorText, Field, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { whenText } from './FriendHome';
import { label, MEET_MODES } from './labels';

const APP_STATUS: Record<string, string> = { PENDING: '확인 대기', CONFIRMED: '확정', DECLINED: '거절됨', WITHDRAWN: '취소함' };

export function GatheringDetail({ params }: { params: { id: number } }) {
  const { data: g, setData, error } = useLoad(() => friendsApi.gathering(params.id), [params.id]);
  const [message, setMessage] = useState('');
  const [err, setErr] = useState<string | null>(null);
  if (!g) {
    return error ? <View style={s.pad}><ErrorText message={error} /></View> : <Loading />;
  }
  const run = (fn: () => Promise<S['GatheringDetailOut']>) => act(async () => setData(await fn()), setErr);
  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>{g.title}</Text>
      <Text style={s.sub}>
        {whenText(g.start_at)} · {label(MEET_MODES, g.meet_mode)}{g.area ? ` · ${g.area}` : ''} · {g.confirmed_count}/{g.capacity}명
      </Text>
      {g.description ? <Text style={s.body}>{g.description}</Text> : null}
      {g.conditions ? <Text style={s.sub}>조건: {g.conditions}</Text> : null}
      {g.meet_detail ? (
        <Card><Text style={s.label}>만날 장소·링크 (확정된 사람만 보여요)</Text><Text style={s.body}>{g.meet_detail}</Text></Card>
      ) : null}

      {g.is_host ? (
        <>
          <Text style={s.h2}>신청한 사람</Text>
          {(g.applications ?? []).map(a => (
            <Card key={a.user_id}>
              <Text style={s.h2}>{a.display_name}</Text>
              {a.message ? <Text style={s.body}>“{a.message}”</Text> : null}
              <Text style={s.sub}>{APP_STATUS[a.status] ?? a.status}</Text>
              {a.status === 'PENDING' && (
                <View style={s.row}>
                  <Button title="확정" onPress={() => run(() => friendsApi.decideApplicant(g.id, a.user_id, 'confirm'))} />
                  <Button title="거절" kind="ghost" onPress={() => run(() => friendsApi.decideApplicant(g.id, a.user_id, 'decline'))} />
                </View>
              )}
            </Card>
          ))}
        </>
      ) : g.my_application ? (
        <>
          <Text style={s.h2}>내 신청: {APP_STATUS[g.my_application] ?? g.my_application}</Text>
          {['PENDING', 'CONFIRMED'].includes(g.my_application) && (
            <Button title="신청 취소" kind="ghost" onPress={() => run(() => friendsApi.withdraw(g.id))} />
          )}
        </>
      ) : g.state === 'OPEN' ? (
        <>
          <Field label="한마디 (선택)" value={message} onChangeText={setMessage} maxLength={100} />
          <Button title="참여 신청" testID="apply" onPress={() => run(() => friendsApi.apply(g.id, message || undefined))} />
        </>
      ) : (
        <Text style={s.sub}>모집이 끝났어요</Text>
      )}
      <ErrorText message={err} />
      {!g.is_host && <Button title="신고" kind="quiet" onPress={() => askReport('GATHERING', g.id)} />}
    </ScrollView>
  );
}

export function GatheringCreate() {
  const nav = useNav();
  const acts = useLoad(() => friendsApi.activities(), []);
  const [activity, setActivity] = useState<string | null>(null);
  const [meetMode, setMeetMode] = useState('OFFLINE');
  const [title, setTitle] = useState('');
  const [area, setArea] = useState('');
  const [description, setDescription] = useState('');
  const [meetDetail, setMeetDetail] = useState('');
  const [hoursLater, setHoursLater] = useState(3);
  const [capacity, setCapacity] = useState(4);
  const [err, setErr] = useState<string | null>(null);

  const submit = () =>
    act(
      async () => {
        const g = await friendsApi.createGathering({
          activity: activity!, title, meet_mode: meetMode, area: area || null, description: description || null,
          meet_detail: meetDetail || null, capacity,
          start_at: new Date(Date.now() + hoursLater * 3600_000).toISOString(),
        });
        nav.replace('GatheringDetail', { id: g.id });
      },
      setErr,
    );

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.label}>활동</Text>
      <View style={s.wrap}>
        {(acts.data ?? []).map(a => <Chip key={a.code} label={a.label} selected={activity === a.code} onPress={() => setActivity(a.code)} />)}
      </View>
      <Field label="제목" value={title} onChangeText={setTitle} maxLength={50} placeholder="예: 오늘 저녁 롤 5인 큐" />
      <Text style={s.label}>방식</Text>
      <View style={s.wrap}>
        {MEET_MODES.filter(([c]) => c !== 'BOTH').map(([c, l]) => <Chip key={c} label={l} selected={meetMode === c} onPress={() => setMeetMode(c)} />)}
      </View>
      {meetMode === 'OFFLINE' && <Field label="대략적인 위치" value={area} onChangeText={setArea} maxLength={30} placeholder="예: 역삼역 근처" />}
      <Text style={s.label}>언제 (지금부터)</Text>
      <View style={s.wrap}>
        {[1, 3, 6, 24, 48, 72].map(h => <Chip key={h} label={h < 24 ? `${h}시간 뒤` : `${h / 24}일 뒤`} selected={hoursLater === h} onPress={() => setHoursLater(h)} />)}
      </View>
      <Text style={s.label}>정원 (나 포함)</Text>
      <View style={s.wrap}>
        {[2, 3, 4, 5, 6, 8, 10].map(n => <Chip key={n} label={`${n}명`} selected={capacity === n} onPress={() => setCapacity(n)} />)}
      </View>
      <Field label="설명 (선택)" value={description} onChangeText={setDescription} maxLength={500} multiline />
      <Field label="만날 장소·링크 (확정된 사람에게만 보여요)" value={meetDetail} onChangeText={setMeetDetail} maxLength={200} />
      <ErrorText message={err} />
      <Button title="올리기" disabled={!activity || !title.trim() || (meetMode === 'OFFLINE' && !area.trim())} onPress={submit} testID="gathering-submit" />
    </ScrollView>
  );
}
