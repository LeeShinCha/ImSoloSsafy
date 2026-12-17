// 친구 소개 쓰기: 소개된 사람이 승인해야 공개된다. 연락처는 쓸 수 없다.
import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import { useNav } from '../../community/Stack';
import { Button, Chip, ErrorText, Field, s } from '../../community/ui/kit';
import { act } from '../../community/ui/useLoad';
import { PURPOSES, RELATIONSHIPS } from './labels';

export function IntroWrite({ params }: { params: { userId: string; name: string } }) {
  const nav = useNav();
  const [purpose, setPurpose] = useState('FRIEND');
  const [relationship, setRelationship] = useState('FRIEND');
  const [personality, setPersonality] = useState('');
  const [hobbies, setHobbies] = useState('');
  const [reason, setReason] = useState('');
  const [goodMatch, setGoodMatch] = useState('');
  const [hashtags, setHashtags] = useState('');
  const [err, setErr] = useState<string | null>(null);

  const submit = () =>
    act(
      () =>
        friendsApi.writeIntro(params.userId, {
          purpose, relationship, personality, reason,
          hobbies: hobbies || null, good_match: goodMatch || null,
          hashtags: hashtags.split(/[\s,]+/).filter(Boolean),
        }),
      setErr,
      () => {
        Alert.alert('소개를 보냈어요', `${params.name} 님이 승인하면 공개돼요.`);
        nav.pop();
      },
    );

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>{params.name} 님 소개하기</Text>
      <Text style={s.label}>어떤 소개인가요?</Text>
      <View style={s.wrap}>
        {PURPOSES.map(([c, l]) => <Chip key={c} label={l} selected={purpose === c} onPress={() => setPurpose(c)} />)}
      </View>
      <Text style={s.label}>나와의 관계</Text>
      <View style={s.wrap}>
        {RELATIONSHIPS.map(([c, l]) => <Chip key={c} label={l} selected={relationship === c} onPress={() => setRelationship(c)} />)}
      </View>
      <Field label="성격" value={personality} onChangeText={setPersonality} maxLength={200} multiline />
      <Field label="취미 (선택)" value={hobbies} onChangeText={setHobbies} maxLength={150} />
      <Field label="추천하는 이유" value={reason} onChangeText={setReason} maxLength={200} multiline />
      <Field label="이런 사람과 잘 맞아요 (선택)" value={goodMatch} onChangeText={setGoodMatch} maxLength={150} />
      <Field label="해시태그 (선택, 5개까지)" placeholder="#보드게임 #야식" value={hashtags} onChangeText={setHashtags}
        hint="전화번호·카톡 아이디 같은 연락처는 쓸 수 없어요" />
      <ErrorText message={err} />
      <Button title="소개 보내기" disabled={!personality.trim() || !reason.trim()} onPress={submit} testID="intro-submit" />
    </ScrollView>
  );
}
