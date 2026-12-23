import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { Button, Chip, ErrorText, Field, Loading, s } from '../../community/ui/kit';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { MEET_MODES, TIME_SLOTS, toggle } from './labels';

export function FriendListingWrite() {
  const profile = useLoad(() => friendsApi.me(), []);
  const activities = useLoad(() => friendsApi.activities(), []);
  if (profile.error || activities.error) return <ErrorText message={profile.error ?? activities.error} />;
  if (!profile.data || !activities.data) return <Loading />;
  return <ListingForm profile={profile.data} options={activities.data} />;
}

function ListingForm({ profile, options }: { profile: S['MyFriendProfileOut']; options: S['ActivityOut'][] }) {
  const nav = useNav();
  const [title, setTitle] = useState(profile.listing_title ?? '');
  const [body, setBody] = useState(profile.listing_body ?? '');
  const [activities, setActivities] = useState(profile.activities);
  const [timeSlots, setTimeSlots] = useState(profile.time_slots);
  const [area, setArea] = useState(profile.area ?? '');
  const [mode, setMode] = useState(profile.meet_mode ?? '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = !!title.trim() && !!body.trim() && activities.length > 0 && !saving;

  async function publish(acknowledged: boolean) {
    setSaving(true);
    setError(null);
    try {
      await friendsApi.publishListing({
        title, body, activities, time_slots: timeSlots, area,
        meet_mode: mode === 'ONLINE' || mode === 'OFFLINE' || mode === 'BOTH' ? mode : null,
        ack_reveal_notice: acknowledged,
      });
      Alert.alert('글을 공개했어요');
      nav.pop();
    } catch (cause) {
      setError(errMsg(cause));
    } finally {
      setSaving(false);
    }
  }

  function submit() {
    if (profile.is_open) {
      publish(false);
      return;
    }
    Alert.alert('글을 공개할까요?',
      '익명 이름과 글이 다른 교육생에게 보여요. 친구가 되고 서로 메시지를 3번 이상 보낸 뒤 둘 다 동의하면 실명이 공개돼요.', [
        { text: '취소', style: 'cancel' },
        { text: '공개하기', onPress: () => publish(true) },
      ]);
  }

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Field label="제목" placeholder="예: 주말에 영화 같이 볼 분" value={title} onChangeText={setTitle} maxLength={70} testID="listing-title" />
      <Field label="내용" value={body} onChangeText={setBody} multiline maxLength={1000} testID="listing-body" />
      <Text style={s.label}>관심사</Text>
      <View style={s.wrap}>
        {options.map(a => <Chip key={a.code} label={a.label} selected={activities.includes(a.code)}
          onPress={() => setActivities(current => toggle(current, a.code))} />)}
      </View>
      <Text style={s.label}>시간대</Text>
      <View style={s.wrap}>
        {TIME_SLOTS.map(([code, name]) => <Chip key={code} label={name} selected={timeSlots.includes(code)}
          onPress={() => setTimeSlots(current => toggle(current, code))} />)}
      </View>
      <Field label="지역" value={area} onChangeText={setArea} maxLength={30} />
      <Text style={s.label}>만남 방식</Text>
      <View style={s.wrap}>
        {MEET_MODES.map(([code, name]) => <Chip key={code} label={name} selected={mode === code}
          onPress={() => setMode(current => current === code ? '' : code)} />)}
      </View>
      <ErrorText message={error} />
      <Button title={saving ? '공개하는 중' : '공개하기'} disabled={!ready} onPress={submit} testID="listing-publish" />
    </ScrollView>
  );
}
