// 내 친구 소개 관리
// - 나를 소개한 글: 대기 중인 버전을 승인 / 수정 요청(메모) / 거절, 공개 중이면 내리기, 받은 연결 요청 수락·거절
// - 내가 쓴 글: 상태와 수정 요청 메모 확인, 고쳐 쓰기(새 버전 → 재승인 전까지 기존 공개 버전 유지), 철회
import { useState } from 'react';
import { Alert, ScrollView, Text, TextInput, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, Empty, ErrorText, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { label, PURPOSES, RELATIONSHIPS } from './labels';

type Tab = 'subject' | 'author';
type Rev = S['RevisionOut'];

const STATUS: Record<string, string> = {
  PENDING: '승인 대기', PUBLISHED: '공개 중', REJECTED: '거절됨', HIDDEN: '내려짐', WITHDRAWN: '철회됨',
};
const REV_STATE: Record<string, string> = {
  PENDING: '승인 대기', CHANGES_REQUESTED: '수정 요청됨', APPROVED: '승인됨',
};

function RevisionView({ r }: { r: Rev }) {
  return (
    <View style={{ gap: 2 }}>
      {r.title ? <Text style={s.h2}>{r.title}</Text> : null}
      <Text style={s.body}>성격: {r.personality}</Text>
      {r.hobbies ? <Text style={s.body}>취미: {r.hobbies}</Text> : null}
      <Text style={s.body}>추천 이유: {r.reason}</Text>
      {r.good_match ? <Text style={s.body}>잘 맞을 사람: {r.good_match}</Text> : null}
      {r.hashtags?.length ? <Text style={s.sub}>{r.hashtags.map(h => `#${h}`).join(' ')}</Text> : null}
    </View>
  );
}

function SubjectIntro({ i, onDone, setErr }: { i: S['IntroOut']; onDone: () => void; setErr: (m: string | null) => void }) {
  const pending = (i.revisions ?? []).find(r => r.state === 'PENDING');
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState('');
  const decide = (action: 'approve' | 'request-changes' | 'reject') =>
    act(() => friendsApi.decideRevision(i.id, pending!.rev_no, action, action === 'request-changes' ? note.trim() : undefined),
      setErr, () => { setAsking(false); setNote(''); onDone(); });
  const confirmReject = () =>
    Alert.alert('이 소개를 거절할까요?', '거절하면 공개되지 않아요. 작성자에게는 거절됐다고만 알려요.', [
      { text: '취소', style: 'cancel' },
      { text: '거절', style: 'destructive', onPress: () => decide('reject') },
    ]);
  const confirmHide = () =>
    Alert.alert('소개를 내릴까요?', '내리면 다시 공개할 수 없어요.', [
      { text: '취소', style: 'cancel' },
      { text: '내리기', style: 'destructive', onPress: () => act(() => friendsApi.hideIntro(i.id), setErr, onDone) },
    ]);
  return (
    <Card testID={`subject-intro-${i.id}`}>
      <Text style={s.sub}>
        {label(PURPOSES, i.purpose)} 소개 · 작성자와 {label(RELATIONSHIPS, i.relationship)} · {STATUS[i.status] ?? i.status}
      </Text>
      {pending ? (
        <>
          <Text style={s.h2}>{i.published ? '고친 소개가 승인을 기다려요' : '나를 소개하는 글이 승인을 기다려요'}</Text>
          <RevisionView r={pending} />
          {asking ? (
            <View style={{ gap: 8 }}>
              <TextInput style={s.input} value={note} onChangeText={setNote} maxLength={200} multiline
                placeholder="어떻게 고쳐 주면 좋을지 적어 주세요 (작성자에게만 보여요)" testID={`note-${i.id}`} />
              <View style={s.row}>
                <Button title="수정 요청 보내기" disabled={!note.trim()} onPress={() => decide('request-changes')}
                  testID={`send-changes-${i.id}`} />
                <Button title="취소" kind="ghost" onPress={() => setAsking(false)} />
              </View>
            </View>
          ) : (
            <View style={s.row}>
              <Button title="승인" onPress={() => decide('approve')} testID={`approve-${i.id}`} />
              <Button title="수정 요청" kind="ghost" onPress={() => setAsking(true)} testID={`ask-changes-${i.id}`} />
              <Button title="거절" kind="ghost" onPress={confirmReject} testID={`reject-${i.id}`} />
            </View>
          )}
        </>
      ) : i.published ? (
        <RevisionView r={i.published} />
      ) : null}
      {i.status === 'PUBLISHED' && <Button title="소개 내리기" kind="ghost" onPress={confirmHide} testID={`hide-${i.id}`} />}
    </Card>
  );
}

function AuthorIntro({ i, onDone, setErr }: { i: S['IntroOut']; onDone: () => void; setErr: (m: string | null) => void }) {
  const nav = useNav();
  const latest = (i.revisions ?? [])[0];
  const open = !['REJECTED', 'HIDDEN', 'WITHDRAWN'].includes(i.status);
  const confirmWithdraw = () =>
    Alert.alert('소개를 철회할까요?', '철회하면 다시 공개할 수 없어요.', [
      { text: '취소', style: 'cancel' },
      { text: '철회', style: 'destructive', onPress: () => act(() => friendsApi.withdrawIntro(i.id), setErr, onDone) },
    ]);
  return (
    <Card testID={`author-intro-${i.id}`}>
      <Text style={s.sub}>{label(PURPOSES, i.purpose)} 소개 · {STATUS[i.status] ?? i.status}</Text>
      {latest ? <Text style={s.sub}>최근 버전: {REV_STATE[latest.state] ?? latest.state}</Text> : null}
      {latest?.state === 'CHANGES_REQUESTED' && latest.change_note ? (
        <Text style={s.body} testID={`change-note-${i.id}`}>수정 요청: “{latest.change_note}”</Text>
      ) : null}
      {(latest ?? i.published) ? <RevisionView r={(latest ?? i.published)!} /> : null}
      {open && (
        <View style={s.row}>
          <Button title="고쳐 쓰기" kind="ghost" testID={`revise-${i.id}`}
            onPress={() => nav.push('IntroWrite', { introId: i.id, initial: latest ?? i.published })} />
          <Button title="철회" kind="ghost" onPress={confirmWithdraw} testID={`withdraw-${i.id}`} />
        </View>
      )}
    </Card>
  );
}

export function IntroManage() {
  const [tab, setTab] = useState<Tab>('subject');
  const [err, setErr] = useState<string | null>(null);
  const list = useLoad(() => friendsApi.myIntros(tab), [tab]);
  const conns = useLoad(() => (tab === 'subject' ? friendsApi.connections('inbox') : Promise.resolve([])), [tab]);
  const reload = () => { list.reload(); conns.reload(); };
  const intros = list.data ?? [];
  return (
    <ScrollView contentContainerStyle={s.pad}>
      <View style={s.row}>
        <Chip label="나를 소개한 글" selected={tab === 'subject'} onPress={() => setTab('subject')} testID="tab-subject" />
        <Chip label="내가 쓴 글" selected={tab === 'author'} onPress={() => setTab('author')} testID="tab-author" />
      </View>
      <ErrorText message={list.error ?? conns.error ?? err} />
      {(list.loading || conns.loading) && <Loading />}
      {tab === 'subject' && (conns.data ?? []).length > 0 && (
        <>
          <Text style={s.h2}>받은 연결 요청</Text>
          {(conns.data ?? []).map(c => (
            <Card key={c.id} testID={`conn-${c.id}`}>
              <Text style={s.body}>내 소개글을 보고 친구가 되고 싶대요.</Text>
              {c.message ? <Text style={s.body}>“{c.message}”</Text> : null}
              <View style={s.row}>
                <Button title="수락" testID={`conn-accept-${c.id}`}
                  onPress={() => act(() => friendsApi.respondConnection(c.id, 'accept'), setErr,
                    () => { Alert.alert('친구가 됐어요', '내 친구 탭에서 대화할 수 있어요.'); reload(); })} />
                <Button title="거절" kind="ghost" testID={`conn-decline-${c.id}`}
                  onPress={() => act(() => friendsApi.respondConnection(c.id, 'decline'), setErr, reload)} />
              </View>
            </Card>
          ))}
        </>
      )}
      {tab === 'subject'
        ? intros.map(i => <SubjectIntro key={i.id} i={i} onDone={reload} setErr={setErr} />)
        : intros.map(i => <AuthorIntro key={i.id} i={i} onDone={reload} setErr={setErr} />)}
      {!list.loading && !intros.length && (
        <Empty text={tab === 'subject' ? '나를 소개한 글이 없어요' : '내가 쓴 소개가 없어요'} />
      )}
    </ScrollView>
  );
}
