// 글쓰기·수정. 올리면 AI 검증을 거쳐 공개된다: 바로 공개 / 표현 수정 권고 / 등록 제한(이의 제기) / 운영자 검토.
import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { boardApi, reasonsText } from '../../api/board';
import { ApiError } from '../../api/client';
import type { S } from '../../api/http';
import { useNav } from '../../nav/Stack';
import { Button, Card, Chip, ErrorText, Field, s } from '../../ui/kit';
import { errMsg, useLoad } from '../../ui/useLoad';

type Mod = { moderation_id?: number | null; decision?: string; reason_codes?: string[] | null };

export function moderationNotice(status: string, m?: Mod | null) {
  const why = reasonsText(m?.reason_codes);
  switch (status) {
    case 'BLOCKED':
      return `등록할 수 없는 표현이 있어요${why ? ` (${why})` : ''}. 잘못 판단됐다면 이의 제기할 수 있어요.`;
    case 'REVIEW':
      return '운영자가 확인한 뒤 공개돼요.';
    case 'PENDING':
      return m?.decision === 'SUGGEST_EDIT' ? `표현을 다듬으면 올릴 수 있어요${why ? ` (${why})` : ''}.` : '검토 중이에요. 곧 공개돼요.';
    case 'HIDDEN':
      return '신고가 접수돼 운영자 확인 전까지 가려졌어요.';
    default:
      return '';
  }
}

export function AppealBox({ moderationId }: { moderationId: number }) {
  const [body, setBody] = useState('');
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (msg) {
    return <Text style={s.sub}>{msg}</Text>;
  }
  return (
    <View style={{ gap: 8 }}>
      <Field label="이의 제기" placeholder="왜 문제가 없는지 적어 주세요" value={body} onChangeText={setBody} maxLength={1000} multiline />
      <ErrorText message={err} />
      <Button title="이의 제기 보내기" kind="ghost" disabled={!body.trim()} testID="appeal"
        onPress={() => boardApi.appeal(moderationId, body.trim())
          .then(() => setMsg('이의 제기를 접수했어요. 결과는 알림으로 알려 드려요.'))
          .catch(e => setErr(errMsg(e)))} />
    </View>
  );
}

export function PostWrite({ params }: { params: { board?: string; edit?: S['PostDetail'] } }) {
  const nav = useNav();
  const edit = params.edit;
  const boards = useLoad(() => boardApi.boards(), []);
  const [board, setBoard] = useState(edit?.board ?? params.board ?? 'FREE');
  const [title, setTitle] = useState(edit?.title ?? '');
  const [body, setBody] = useState(edit?.body ?? '');
  const [options, setOptions] = useState<string[]>(['', '']);
  const [days, setDays] = useState(3);
  const [result, setResult] = useState<{ id: number; status: string; mod: Mod | null } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const allowPoll = !edit && boards.data?.find(b => b.code === board)?.allow_poll;

  const submit = async () => {
    setErr(null);
    try {
      const out = edit
        ? await boardApi.edit(edit.id, title, body)
        : await boardApi.write({
            board, title, body,
            poll: allowPoll
              ? { options: options.map(o => o.trim()).filter(Boolean), closes_at: new Date(Date.now() + days * 86400_000).toISOString() }
              : null,
          });
      if (out.status === 'PUBLISHED') {
        nav.replace('PostDetail', { id: out.id });
        return;
      }
      setResult({ id: out.id, status: out.status, mod: out.moderation });
    } catch (e) {
      if (e instanceof ApiError && (e.code === 'MODERATION_BLOCKED' || e.code === 'MODERATION_SUGGEST_EDIT')) {
        const b = e.body as unknown as Mod & { content_id?: number };
        const status = e.code === 'MODERATION_BLOCKED' ? 'BLOCKED' : 'PENDING';
        setResult({ id: b.content_id ?? 0, status, mod: { ...b, decision: e.code === 'MODERATION_BLOCKED' ? 'BLOCK' : 'SUGGEST_EDIT' } });
        return;
      }
      setErr(errMsg(e));
    }
  };

  const retryEdit = async () => {
    // 수정 권고를 받은 글은 같은 글을 고쳐서 다시 검증받는다 (버전 +1)
    if (!result) return;
    try {
      const out = await boardApi.edit(result.id, title, body);
      if (out.status === 'PUBLISHED') {
        nav.replace('PostDetail', { id: out.id });
      } else {
        setResult({ id: out.id, status: out.status, mod: out.moderation });
      }
    } catch (e) {
      if (e instanceof ApiError && e.code.startsWith('MODERATION_')) {
        const b = e.body as unknown as Mod;
        setResult({ ...result, status: e.code === 'MODERATION_BLOCKED' ? 'BLOCKED' : 'PENDING', mod: { ...b, decision: e.code === 'MODERATION_BLOCKED' ? 'BLOCK' : 'SUGGEST_EDIT' } });
      } else {
        setErr(errMsg(e));
      }
    }
  };

  return (
    <ScrollView contentContainerStyle={s.pad}>
      {!edit && (
        <View style={s.wrap}>
          {(boards.data ?? []).map(b => <Chip key={b.code} label={b.name} selected={board === b.code} onPress={() => setBoard(b.code)} />)}
        </View>
      )}
      <Field label="제목" value={title} onChangeText={setTitle} maxLength={100} testID="title" />
      <Field label="내용" value={body} onChangeText={setBody} maxLength={5000} multiline testID="body"
        hint="익명이지만 특정인을 알아볼 수 있는 내용·연락처·비방은 올릴 수 없어요" />
      {allowPoll && (
        <View style={{ gap: 8 }}>
          <Text style={s.label}>투표 선택지 (2~4개)</Text>
          {options.map((o, i) => (
            <Field key={i} label={`선택지 ${i + 1}`} value={o} maxLength={50}
              onChangeText={v => setOptions(options.map((x, j) => (j === i ? v : x)))} />
          ))}
          {options.length < 4 && <Button title="선택지 추가" kind="ghost" onPress={() => setOptions([...options, ''])} />}
          <View style={s.wrap}>
            {[1, 3, 7, 14].map(d => <Chip key={d} label={`${d}일 뒤 마감`} selected={days === d} onPress={() => setDays(d)} />)}
          </View>
        </View>
      )}

      {result ? (
        <Card testID="moderation-result">
          <Text style={s.body}>{moderationNotice(result.status, result.mod)}</Text>
          {result.status === 'PENDING' && result.mod?.decision === 'SUGGEST_EDIT' && (
            <Button title="고쳐서 다시 올리기" onPress={retryEdit} testID="retry" />
          )}
          {result.status === 'BLOCKED' && result.mod?.moderation_id ? <AppealBox moderationId={result.mod.moderation_id} /> : null}
          {result.status === 'REVIEW' && <Button title="확인" kind="ghost" onPress={() => { Alert.alert('검토 후 알려 드릴게요'); nav.pop(); }} />}
        </Card>
      ) : (
        <Button title={edit ? '수정하기' : '올리기'} disabled={!title.trim() || !body.trim()} onPress={submit} testID="submit" />
      )}
      <ErrorText message={err} />
    </ScrollView>
  );
}
