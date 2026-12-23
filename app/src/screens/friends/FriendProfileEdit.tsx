// 내 친구 프로필: 표시 이름은 서버가 만든 익명 이름 (다시 뽑기만 가능)
import { useEffect, useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import type { S } from '../../api/http';
import { Button, Chip, ErrorText, Field, Loading, s, Toggle } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { GROUP_SIZES, LIFE, MEET_MODES, TIME_SLOTS, toggle } from './labels';

export function FriendProfileEdit() {
  const me = useLoad(() => friendsApi.me(), []);
  const acts = useLoad(() => friendsApi.activities(), []);
  const tags = useLoad(() => friendsApi.tags(), []);
  const [form, setForm] = useState<S['MyFriendProfileOut'] | null>(null);
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (me.data) {
      setForm(me.data);
    }
  }, [me.data]);
  if (!form) {
    return me.error ? <ErrorText message={me.error} /> : <Loading />;
  }
  const set = (patch: Partial<S['MyFriendProfileOut']>) => { setSaved(false); setForm({ ...form, ...patch }); };

  const save = () =>
    act(async () => {
      const out = await friendsApi.saveMe({
        bio: form.bio, activities: form.activities, tag_ids: form.tag_ids, want_activities: form.want_activities,
        time_slots: form.time_slots, area: form.area, meet_mode: form.meet_mode, group_size: form.group_size,
        life_pattern: form.life_pattern, hide_from_class: form.hide_from_class, hide_campus: form.hide_campus,
        contact_note: form.contact_note, contact_agree: agree,
      });
      setForm(out);
      setSaved(true);
    }, setErr);

  const setOpen = (open: boolean) => {
    if (!open) {
      act(() => friendsApi.participate(false).then(setForm), setErr);
      return;
    }
    Alert.alert(
      '친구 찾기에 참여할까요?',
      '익명 이름과 프로필이 다른 교육생 추천에 보여요. 친구가 되고 서로 3번 이상 대화한 뒤 둘 다 동의해야 실명이 공개돼요.',
      [
        { text: '취소', style: 'cancel' },
        { text: '참여', onPress: () => act(() => friendsApi.participate(true, true).then(setForm), setErr) },
      ],
    );
  };

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <View style={[s.row, { justifyContent: 'space-between' }]}>
        <View>
          <Text style={s.sub}>내 익명 이름</Text>
          <Text style={s.h1} testID="alias">{form.display_name}</Text>
        </View>
        <Button title="다시 뽑기" kind="ghost" testID="reroll"
          onPress={() => act(async () => set({ display_name: (await friendsApi.rerollAlias()).display_name }), setErr)} />
      </View>
      <View style={[s.row, { justifyContent: 'space-between' }]}>
        <Text style={s.h2}>친구 찾기 참여</Text>
        <Toggle label="친구 찾기 참여" value={form.is_open} onChange={setOpen} testID="open-switch" />
      </View>

      <Field label="한 줄 소개" value={form.bio ?? ''} maxLength={200} onChangeText={bio => set({ bio })} />
      <Text style={s.label}>하는 활동</Text>
      <View style={s.wrap}>
        {(acts.data ?? []).map(a => (
          <Chip key={a.code} label={a.label} selected={form.activities.includes(a.code)}
            onPress={() => set({ activities: toggle(form.activities, a.code) })} />
        ))}
      </View>
      <Text style={s.label}>같이 하고 싶은 활동</Text>
      <View style={s.wrap}>
        {(acts.data ?? []).map(a => (
          <Chip key={a.code} label={a.label} selected={form.want_activities.includes(a.code)}
            onPress={() => set({ want_activities: toggle(form.want_activities, a.code) })} />
        ))}
      </View>
      <Text style={s.label}>관심 태그</Text>
      <View style={s.wrap}>
        {(tags.data ?? []).filter(t => form.activities.includes(t.activity)).map(t => (
          <Chip key={t.id} label={`#${t.name}`} selected={form.tag_ids.includes(t.id)}
            onPress={() => set({ tag_ids: toggle(form.tag_ids, t.id) })} />
        ))}
      </View>
      <Text style={s.label}>가능한 시간</Text>
      <View style={s.wrap}>
        {TIME_SLOTS.map(([c, l]) => (
          <Chip key={c} label={l} selected={form.time_slots.includes(c)} onPress={() => set({ time_slots: toggle(form.time_slots, c) })} />
        ))}
      </View>
      <Text style={s.label}>만나는 방식</Text>
      <View style={s.wrap}>
        {MEET_MODES.map(([c, l]) => <Chip key={c} label={l} selected={form.meet_mode === c} onPress={() => set({ meet_mode: c })} />)}
      </View>
      <Text style={s.label}>선호 인원</Text>
      <View style={s.wrap}>
        {GROUP_SIZES.map(([c, l]) => <Chip key={c} label={l} selected={form.group_size === c} onPress={() => set({ group_size: c })} />)}
      </View>
      <Text style={s.label}>생활 패턴</Text>
      <View style={s.wrap}>
        {LIFE.map(([c, l]) => <Chip key={c} label={l} selected={form.life_pattern === c} onPress={() => set({ life_pattern: c })} />)}
      </View>
      <Field label="대략적인 지역" placeholder="예: 역삼" value={form.area ?? ''} maxLength={30} onChangeText={area => set({ area })} />

      <View style={[s.row, { justifyContent: 'space-between' }]}>
        <View style={{ flex: 1 }}>
          <Text style={s.h2}>우리 반 숨기기</Text>
          <Text style={s.sub}>우리 반에게 나를 보이지 않고, 나에게도 우리 반을 추천하지 않아요</Text>
        </View>
        <Toggle label="우리 반 숨기기" value={form.hide_from_class} onChange={v => set({ hide_from_class: v })} />
      </View>
      <View style={[s.row, { justifyContent: 'space-between' }]}>
        <Text style={s.h2}>캠퍼스 숨기기</Text>
        <Toggle label="캠퍼스 숨기기" value={form.hide_campus} onChange={v => set({ hide_campus: v })} />
      </View>

      <Field label="친구에게만 보이는 연락 수단 (선택)" placeholder="예: 카톡 아이디" value={form.contact_note ?? ''}
        maxLength={100} onChangeText={contact_note => set({ contact_note })}
        hint="친구가 된 사람에게만 보여요. 저장하려면 아래 동의가 필요해요." />
      {form.contact_note && !form.contact_agreed_at ? (
        <View style={[s.row, { justifyContent: 'space-between' }]}>
          <Text style={[s.sub, { flex: 1 }]}>친구에게 연락 수단을 보여 주는 데 동의해요</Text>
          <Toggle label="친구에게 연락 수단을 보여 주는 데 동의" value={agree} onChange={setAgree} />
        </View>
      ) : null}

      <ErrorText message={err} />
      <Button title={saved ? '저장했어요' : '저장'} onPress={save} testID="save-profile" />
      <Button title="연락 수단 지우기" kind="ghost"
        onPress={() => act(() => friendsApi.visibility({ close: false, hide_from_class: false, hide_campus: false, clear_contact: true }).then(setForm), setErr)} />
    </ScrollView>
  );
}
