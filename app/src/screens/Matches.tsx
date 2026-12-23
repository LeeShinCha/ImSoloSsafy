import { useCallback, useState } from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { api, photoSource, unwrap } from '../api/client';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import {
  Body,
  Button,
  Card,
  Check,
  ConfirmButton,
  ErrorText,
  Field,
  Go,
  Hint,
  List,
  Loading,
  Screen,
  Title,
} from '../ui/kit';
import { Person } from '../ui/Person';
import { ReportBlock } from '../ui/ReportBlock';
import { color } from '../ui/theme';

const loadMatches = () => unwrap(api.GET('/api/v1/matches'));
const loadSent = () => unwrap(api.GET('/api/v1/reactions/sent'));
const dateOf = (iso: string) => {
  const d = new Date(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일`;
};

const loadMatch = (matchId: number) =>
  unwrap(api.GET('/api/v1/matches/{match_id}', { params: { path: { match_id: matchId } } }));

/** 매칭 한 줄: 얼굴, 이름, 매칭된 날. 사진을 못 받으면 이름 첫 글자를 보여 준다. */
function MatchRow({ matchId, name, when, onPress }: { matchId: number; name: string; when: string; onPress: () => void }) {
  const load = useCallback(() => loadMatch(matchId).catch(() => null), [matchId]);
  const photo = useLoad(load).data?.partner?.photos?.[0];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${name}, ${when}`}
      onPress={onPress}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <View style={styles.face}>
        {photo ? <Image source={photoSource(photo.url)} style={styles.photo} /> : <Text style={styles.initial}>{name.slice(0, 1)}</Text>}
      </View>
      <View style={styles.words}>
        <Text style={styles.name}>{name}</Text>
        <Text style={styles.when}>{when}에 매칭</Text>
      </View>
      <Go />
    </Pressable>
  );
}

export function Matches() {
  const nav = useNav();
  const { data, error, reload } = useLoad(loadMatches);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  return (
    <Screen title="매칭">
      {data.length === 0 && <Body>아직 매칭이 없어요. 서로 관심을 보내면 여기에 보여요.</Body>}
      <List>
        {data.map(m => (
          <MatchRow
            key={m.match_id}
            matchId={m.match_id}
            name={m.partner.name}
            when={dateOf(m.created_at)}
            onPress={() => nav.push({ name: 'match', matchId: m.match_id })}
          />
        ))}
      </List>
      <Button label="내가 보낸 관심" tone="plain" onPress={() => nav.push({ name: 'sentLikes' })} />
    </Screen>
  );
}

export function SentLikes() {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad(loadSent);
  const action = useAction();
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const withdraw = (userId: string) =>
    action.run(async () => {
      await unwrap(api.DELETE('/api/v1/reactions/{target_id}', { params: { path: { target_id: userId } } }));
      setData(data.filter(l => l.user_id !== userId));
    });
  return (
    <Screen title="내가 보낸 관심" onBack={nav.back}>
      <Hint>매칭되기 전까지 거둘 수 있어요. 상대에게 알리지 않아요.</Hint>
      <ErrorText>{action.error}</ErrorText>
      {data.length === 0 && <Body>보낸 관심이 없어요.</Body>}
      {data.map(l => (
        <Card key={l.user_id}>
          <Title>{l.name}</Title>
          <Hint>{dateOf(l.created_at)}에 보냄</Hint>
          <Button
            label="관심 거두기"
            tone="plain"
            disabled={action.busy}
            onPress={() => withdraw(l.user_id)}
          />
        </Card>
      ))}
    </Screen>
  );
}

export function MatchDetail({ matchId }: { matchId: number }) {
  const nav = useNav();
  const load = useCallback(() => loadMatch(matchId), [matchId]);
  const { data, error, reload, setData } = useLoad(load);
  const action = useAction();
  const [note, setNote] = useState('');
  const [agree, setAgree] = useState(false);
  const [editing, setEditing] = useState(false);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const params = { path: { match_id: matchId } };
  const share = () =>
    action.run(async () => {
      setData(
        await unwrap(
          api.POST('/api/v1/matches/{match_id}/contact', {
            params,
            body: { contact_note: note.trim(), agree: true },
          }),
        ),
      );
      setEditing(false);
      setAgree(false);
    });
  const unshare = () =>
    action.run(async () => {
      await unwrap(api.DELETE('/api/v1/matches/{match_id}/contact', { params }));
      setData({ ...data, my_contact: null });
    });
  const end = () =>
    action.run(async () => {
      await unwrap(api.POST('/api/v1/matches/{match_id}/end', { params }));
      nav.home('matches');
    });

  return (
    <Screen title="매칭" onBack={nav.back}>
      {data.partner ? <Person person={data.partner} /> : <Body>지금은 상대의 프로필을 볼 수 없어요.</Body>}
      <Button label="궁합 리포트 보기" onPress={() => nav.push({ name: 'report', matchId })} />
      <Card>
        <Title>상대의 연락 수단</Title>
        <Body>{data.partner_contact ?? '아직 공유하지 않았어요.'}</Body>
      </Card>
      <Card>
        <Title>내 연락 수단</Title>
        {data.my_contact && !editing ? (
          <>
            <Body>{data.my_contact}</Body>
            <Button
              label="바꾸기"
              tone="plain"
              onPress={() => {
                setNote(data.my_contact ?? '');
                setEditing(true);
              }}
            />
            <Button label="공유 취소" tone="danger" disabled={action.busy} onPress={unshare} />
          </>
        ) : (
          <>
            <Field
              label="오픈채팅 링크나 아이디"
              value={note}
              onChangeText={setNote}
              maxLength={100}
              autoCapitalize="none"
            />
            <Check label="이 상대에게 공개하는 데 동의해요" value={agree} onChange={setAgree} />
            <Button label="공유하기" disabled={!note.trim() || !agree || action.busy} onPress={share} />
          </>
        )}
        <ErrorText>{action.error}</ErrorText>
      </Card>
      <ConfirmButton
        label="연결 해제"
        question="매칭이 끝나고 서로 공유한 연락 수단도 지워져요. 누가 해제했는지는 알리지 않아요."
        confirmLabel="해제하기"
        onConfirm={end}
      />
      {data.partner && <ReportBlock userId={data.partner.user_id} onBlocked={() => nav.home('matches')} />}
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { minHeight: 88, flexDirection: 'row', alignItems: 'center', gap: 14 },
  pressed: { opacity: 0.55 },
  face: { width: 64, height: 64, borderRadius: 32, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', backgroundColor: color.petal },
  photo: { width: 64, height: 64 },
  initial: { fontSize: 24, fontWeight: '800', color: color.ink },
  words: { flex: 1, minWidth: 0 },
  name: { fontSize: 18, lineHeight: 26, fontWeight: '700', letterSpacing: -0.4, color: color.ink },
  when: { fontSize: 14, lineHeight: 20, color: color.sub },
});
