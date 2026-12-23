// 친구 소개 쓰기·고쳐 쓰기: 소개된 사람이 승인해야 공개된다(고친 버전도 다시 승인). 연락처는 쓸 수 없다.
import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import { useNav } from '../../community/Stack';
import { Button, Chip, ErrorText, Field, s } from '../../community/ui/kit';
import { act } from '../../community/ui/useLoad';
import type { S } from '../../api/http';
import { PURPOSES, RELATIONSHIPS } from './labels';

type Params = { userId?: string; name?: string; purpose?: string; introId?: number; initial?: Partial<S['RevisionOut']> };

export function IntroWrite({ params }: { params: Params }) {
  const nav = useNav();
  const init = params.initial ?? {};
  const editing = params.introId != null;
  const [purpose, setPurpose] = useState(params.purpose ?? 'FRIEND');
  const [relationship, setRelationship] = useState('FRIEND');
  const [title, setTitle] = useState(init.title ?? '');
  const [personality, setPersonality] = useState(init.personality ?? '');
  const [hobbies, setHobbies] = useState(init.hobbies ?? '');
  const [reason, setReason] = useState(init.reason ?? '');
  const [goodMatch, setGoodMatch] = useState(init.good_match ?? '');
  const [hashtags, setHashtags] = useState((init.hashtags ?? []).map(h => `#${h}`).join(' '));
  const [err, setErr] = useState<string | null>(null);

  const content = () => ({
    title: title.trim() || null, personality, reason,
    hobbies: hobbies || null, good_match: goodMatch || null,
    hashtags: hashtags.split(/[\s,]+/).filter(Boolean),
  });
  const submit = () =>
    editing
      ? act(() => friendsApi.reviseIntro(params.introId!, content()), setErr, () => {
        Alert.alert('고친 소개를 보냈어요', '소개된 사람이 다시 승인할 때까지 지금 공개된 소개가 그대로 보여요.');
        nav.pop();
      })
      : act(() => friendsApi.writeIntro(params.userId!, { purpose, relationship, ...content() }), setErr, () => {
        Alert.alert('소개를 보냈어요', `${params.name} 님이 승인하면 공개돼요.`);
        nav.pop();
      });

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>{editing ? '소개 고쳐 쓰기' : `${params.name} 님 소개하기`}</Text>
      {!editing && (
        <>
          <Text style={s.label}>어떤 소개인가요?</Text>
          <View style={s.wrap}>
            {PURPOSES.map(([c, l]) => <Chip key={c} label={l} selected={purpose === c} onPress={() => setPurpose(c)} />)}
          </View>
          <Text style={s.label}>나와의 관계</Text>
          <View style={s.wrap}>
            {RELATIONSHIPS.map(([c, l]) => <Chip key={c} label={l} selected={relationship === c} onPress={() => setRelationship(c)} />)}
          </View>
        </>
      )}
      <Field label="소개글 제목" value={title} onChangeText={setTitle} maxLength={70}
        placeholder="예: 영화 보고 감상 얘기하는 걸 좋아하는 친구" />
      <Field label="성격" value={personality} onChangeText={setPersonality} maxLength={200} multiline />
      <Field label="취미 (선택)" value={hobbies} onChangeText={setHobbies} maxLength={150} />
      <Field label="추천하는 이유" value={reason} onChangeText={setReason} maxLength={200} multiline />
      <Field label="이런 사람과 잘 맞아요 (선택)" value={goodMatch} onChangeText={setGoodMatch} maxLength={150} />
      <Field label="관심사 태그 (선택, 5개까지)" placeholder="#보드게임 #야식" value={hashtags} onChangeText={setHashtags}
        hint="전화번호·카톡 아이디 같은 연락처는 쓸 수 없어요" />
      <ErrorText message={err} />
      <Button title={editing ? '고친 소개 보내기' : '소개 보내기'} disabled={!personality.trim() || !reason.trim()} onPress={submit} testID="intro-submit" />
    </ScrollView>
  );
}
