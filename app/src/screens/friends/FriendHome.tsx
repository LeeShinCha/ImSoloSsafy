// 친구 탭: 추천(검색) · 내 친구 · 받은 신청 · 지금 친구 구함 · 친구 소개
import { useState } from 'react';
import { Alert, FlatList, ScrollView, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, Empty, ErrorText, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { CAMPUSES, label, MEET_MODES, PURPOSES, RELATIONSHIPS, TIME_SLOTS, toggle } from './labels';

type Tab = 'search' | 'friends' | 'inbox' | 'gatherings' | 'intros';
const TABS: [Tab, string][] = [
  ['search', '추천'], ['friends', '내 친구'], ['inbox', '받은 신청'], ['gatherings', '지금 친구 구함'], ['intros', '친구 소개'],
];

export function FriendCardView({ c, onPress }: { c: S['FriendCard']; onPress?: () => void }) {
  return (
    <Card onPress={onPress} testID={`card-${c.user_id}`}>
      <Text style={s.h2}>{c.display_name}</Text>
      <Text style={s.sub}>
        {[c.campus && label(CAMPUSES, c.campus), c.area, c.meet_mode && label(MEET_MODES, c.meet_mode)].filter(Boolean).join(' · ')}
      </Text>
      {c.bio ? <Text style={s.body}>{c.bio}</Text> : null}
      <View style={s.wrap}>
        {c.activities.map(a => <Chip key={a.code} label={a.label} />)}
        {c.tags.map(t => <Chip key={t} label={`#${t}`} />)}
      </View>
      {c.reasons.length ? <Text style={s.sub}>추천 이유: {c.reasons.join(', ')}</Text> : null}
    </Card>
  );
}

function SearchTab() {
  const nav = useNav();
  const acts = useLoad(() => friendsApi.activities(), []);
  const [activities, setActivities] = useState<string[]>([]);
  const [slots, setSlots] = useState<string[]>([]);
  const [campuses, setCampuses] = useState<string[]>([]);
  const res = useLoad(
    () => friendsApi.search({ activities, time_slots: slots, campuses }),
    [activities.join(), slots.join(), campuses.join()],
  );
  const [more, setMore] = useState<S['FriendCard'][]>([]);
  const [err, setErr] = useState<string | null>(null);

  if (res.data?.participation_required) {
    return (
      <View style={s.pad}>
        <Text style={s.h2}>친구 찾기에 참여해야 추천을 볼 수 있어요</Text>
        <Text style={s.sub}>참여하면 내 친구 프로필(익명 이름)이 다른 사람의 추천에 보여요.</Text>
        <Button title="내 친구 프로필 만들기" onPress={() => nav.push('FriendProfileEdit')} />
      </View>
    );
  }
  const items = [...(res.data?.items ?? []), ...more];
  return (
    <FlatList
      data={items}
      keyExtractor={c => c.user_id}
      contentContainerStyle={s.pad}
      ListHeaderComponent={
        <View style={{ gap: 8 }}>
          <View style={s.wrap}>
            {(acts.data ?? []).map(a => (
              <Chip key={a.code} label={a.label} selected={activities.includes(a.code)}
                onPress={() => { setMore([]); setActivities(toggle(activities, a.code)); }} />
            ))}
          </View>
          <View style={s.wrap}>
            {TIME_SLOTS.map(([c, l]) => (
              <Chip key={c} label={l} selected={slots.includes(c)} onPress={() => { setMore([]); setSlots(toggle(slots, c)); }} />
            ))}
          </View>
          <View style={s.wrap}>
            {CAMPUSES.map(([c, l]) => (
              <Chip key={c} label={l} selected={campuses.includes(c)} onPress={() => { setMore([]); setCampuses(toggle(campuses, c)); }} />
            ))}
          </View>
          <ErrorText message={res.error ?? err} />
          {res.loading && <Loading />}
        </View>
      }
      renderItem={({ item }) => <FriendCardView c={item} onPress={() => nav.push('FriendDetail', { userId: item.user_id })} />}
      ListEmptyComponent={
        res.loading ? undefined : (
          <View>
            <Empty text="조건에 맞는 친구가 없어요" />
            {(res.data?.relax ?? []).map(r => (
              <Text key={r.remove} style={s.sub}>‘{r.remove}’ 조건을 빼면 {r.result_count}명이 있어요</Text>
            ))}
          </View>
        )
      }
      onEndReached={() => {
        const cursor = res.data?.next_cursor;
        if (cursor) {
          act(async () => {
            const page = await friendsApi.search({ activities, time_slots: slots, campuses, cursor });
            setMore(m => [...m, ...page.items]);
            res.setData({ ...res.data!, next_cursor: page.next_cursor });
          }, setErr);
        }
      }}
    />
  );
}

function FriendsTab() {
  const nav = useNav();
  const { data, error, loading } = useLoad(() => friendsApi.friends(), []);
  return (
    <FlatList
      data={data ?? []}
      keyExtractor={c => c.user_id}
      contentContainerStyle={s.pad}
      ListHeaderComponent={<><ErrorText message={error} />{loading && <Loading />}</>}
      renderItem={({ item }) => <FriendCardView c={item} onPress={() => nav.push('Chat', { userId: item.user_id, name: item.display_name })} />}
      ListEmptyComponent={loading ? undefined : <Empty text="아직 친구가 없어요. 추천에서 신청해 보세요" />}
    />
  );
}

function InboxTab() {
  const nav = useNav();
  const [err, setErr] = useState<string | null>(null);
  const inbox = useLoad(() => friendsApi.requests('inbox'), []);
  return (
    <ScrollView contentContainerStyle={s.pad}>
      <ErrorText message={inbox.error ?? err} />
      {inbox.loading && <Loading />}
      {(inbox.data ?? []).filter(r => r.status === 'PENDING').map(r => (
        <Card key={r.id} testID={`req-${r.id}`} onPress={() => nav.push('FriendDetail', { userId: r.from_user_id })}>
          <Text style={s.h2}>{r.other?.display_name ?? '친구 신청'}</Text>
          {r.message ? <Text style={s.body}>“{r.message}”</Text> : null}
          <View style={s.row}>
            <Button title="수락" onPress={() => act(() => friendsApi.respond(r.id, 'accept'), setErr, inbox.reload)} />
            <Button title="거절" kind="ghost" onPress={() => act(() => friendsApi.respond(r.id, 'decline'), setErr, inbox.reload)} />
          </View>
        </Card>
      ))}
      {!inbox.loading && !(inbox.data ?? []).some(r => r.status === 'PENDING') && <Empty text="받은 신청이 없어요" />}
    </ScrollView>
  );
}

function GatheringsTab() {
  const nav = useNav();
  const { data, error, loading } = useLoad(() => friendsApi.gatherings(), []);
  return (
    <FlatList
      data={data ?? []}
      keyExtractor={g => String(g.id)}
      contentContainerStyle={s.pad}
      ListHeaderComponent={
        <View style={{ gap: 8 }}>
          <Button title="모집 글 올리기" onPress={() => nav.push('GatheringCreate')} />
          <ErrorText message={error} />
          {loading && <Loading />}
        </View>
      }
      renderItem={({ item: g }) => (
        <Card onPress={() => nav.push('GatheringDetail', { id: g.id })} testID={`gathering-${g.id}`}>
          <Text style={s.h2}>{g.title}</Text>
          <Text style={s.sub}>
            {new Date(g.start_at).toLocaleString('ko-KR')} · {label(MEET_MODES, g.meet_mode)}{g.area ? ` · ${g.area}` : ''}
          </Text>
          <Text style={s.sub}>{g.confirmed_count}/{g.capacity}명 · {g.state === 'OPEN' ? '모집 중' : g.state === 'FULL' ? '마감' : g.state}</Text>
        </Card>
      )}
      ListEmptyComponent={loading ? undefined : <Empty text="지금 모집 중인 글이 없어요" />}
    />
  );
}

function IntrosTab() {
  const nav = useNav();
  const [purpose, setPurpose] = useState<string | undefined>();
  const [err, setErr] = useState<string | null>(null);
  const { data, error, loading } = useLoad(() => friendsApi.intros(purpose), [purpose]);
  return (
    <FlatList
      data={data ?? []}
      keyExtractor={i => String(i.id)}
      contentContainerStyle={s.pad}
      ListHeaderComponent={
        <View style={{ gap: 8 }}>
          <Button title="내 소개 관리 (승인·연결 요청)" kind="ghost" onPress={() => nav.push('IntroManage')} testID="open-intro-manage" />
          <View style={s.wrap}>
            {PURPOSES.map(([c, l]) => <Chip key={c} label={l} selected={purpose === c} onPress={() => setPurpose(purpose === c ? undefined : c)} />)}
          </View>
          <ErrorText message={error ?? err} />
          {loading && <Loading />}
        </View>
      }
      renderItem={({ item: i }) => {
        const rev = i.published;
        return (
          <Card testID={`intro-${i.id}`}>
            <Text style={s.sub}>{label(PURPOSES, i.purpose)} 소개 · 작성자와 {label(RELATIONSHIPS, i.relationship)}</Text>
            {rev ? (
              <>
                <Text style={s.body}>성격: {rev.personality}</Text>
                {rev.hobbies ? <Text style={s.body}>취미: {rev.hobbies}</Text> : null}
                <Text style={s.body}>추천 이유: {rev.reason}</Text>
                {rev.hashtags?.length ? <Text style={s.sub}>{rev.hashtags.map(h => `#${h}`).join(' ')}</Text> : null}
              </>
            ) : null}
            <Button title="연결 요청" kind="ghost"
              onPress={() => act(() => friendsApi.connect(i.id), setErr, () => Alert.alert('연결을 요청했어요', '소개된 사람이 수락하면 친구가 돼요.'))} />
          </Card>
        );
      }}
      ListEmptyComponent={loading ? undefined : <Empty text="공개된 소개가 없어요" />}
    />
  );
}

export function FriendHome() {
  const nav = useNav();
  const [tab, setTab] = useState<Tab>('search');
  return (
    <View style={s.screen}>
      <View style={[s.row, { padding: 16, paddingBottom: 0, justifyContent: 'space-between' }]}>
        <Button title="5대5 블라인드" onPress={() => nav.push('Blind')} />
        <Button title="내 프로필" kind="ghost" onPress={() => nav.push('FriendProfileEdit')} testID="open-profile" />
      </View>
      <ScrollView horizontal contentContainerStyle={[s.row, { padding: 16 }]} style={{ flexGrow: 0 }}>
        {TABS.map(([k, l]) => <Chip key={k} label={l} selected={tab === k} onPress={() => setTab(k)} testID={`tab-${k}`} />)}
      </ScrollView>
      <View style={{ flex: 1 }}>
        {tab === 'search' && <SearchTab />}
        {tab === 'friends' && <FriendsTab />}
        {tab === 'inbox' && <InboxTab />}
        {tab === 'gatherings' && <GatheringsTab />}
        {tab === 'intros' && <IntrosTab />}
      </View>
    </View>
  );
}
