// 글쓰기·수정. 올리면 AI 검증을 거쳐 공개된다: 바로 공개 / 표현 수정 권고 / 등록 제한(이의 제기) / 운영자 검토.
import { useState } from 'react';
import { Alert, Image, ScrollView, Text, View } from 'react-native';
import { launchImageLibrary } from 'react-native-image-picker';

import { boardApi, PickedImage, reasonsText } from '../../api/board';
import { ApiError } from '../../api/client';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, ErrorText, Field, s } from '../../community/ui/kit';
import { PostImage } from '../../community/ui/PostImage';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { confirmPrecheck } from './precheck';
import { StickerPicker } from './StickerPicker';
import { readSticker, withSticker } from './stickers';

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

/** 이미지 검증 결과 안내 (글과 따로 판정된다. 막혀도 글은 기본 이미지로 보인다) */
export function imageNotice(status: string, m?: Mod | null) {
  const why = reasonsText(m?.reason_codes);
  switch (status) {
    case 'BLOCKED':
      return `이미지를 올릴 수 없어요${why ? ` (${why})` : ''}. 글에는 기본 이미지가 보여요. 다른 이미지로 바꾸거나 이의 제기할 수 있어요.`;
    case 'REVIEW':
      return '이미지는 운영자가 확인한 뒤 보여요. 그동안 기본 이미지가 보여요.';
    case 'PENDING':
      return '이미지를 확인하고 있어요. 곧 보여요.';
    default:
      return '';
  }
}

const IMAGE_MAX = 5 * 1024 * 1024;

export async function pickImage(): Promise<PickedImage | null> {
  // 큰 사진은 기기에서 줄여 보낸다 (서버가 다시 한 번 줄이고 위치정보를 지운다)
  const r = await launchImageLibrary({ mediaType: 'photo', selectionLimit: 1, maxWidth: 2048, maxHeight: 2048, quality: 0.9 });
  const a = r.assets?.[0];
  if (r.didCancel || !a?.uri) {
    return null;
  }
  if (a.type && !['image/jpeg', 'image/png', 'image/webp'].includes(a.type)) {
    throw new Error('JPG, PNG, WEBP 이미지만 올릴 수 있어요');
  }
  if (a.fileSize && a.fileSize > IMAGE_MAX) {
    throw new Error('이미지는 5MB까지 올릴 수 있어요');
  }
  return { uri: a.uri, type: a.type, fileName: a.fileName };
}

export function PostWrite({ params }: { params: { board?: string; edit?: S['PostDetail'] } }) {
  const nav = useNav();
  const edit = params.edit;
  const boards = useLoad(() => boardApi.boards(), []);
  const [board, setBoard] = useState(edit?.board ?? params.board ?? 'FREE');
  const [title, setTitle] = useState(edit?.title ?? '');
  const [draft, setDraft] = useState(() => readSticker(edit?.body ?? ''));
  const body = withSticker(draft.text, draft.sticker);
  const tooLong = [...body].length > 5000;
  const [options, setOptions] = useState<string[]>(['', '']);
  const [days, setDays] = useState(3);
  const [result, setResult] = useState<{ id: number; status: string; mod: Mod | null } | null>(null);
  const [picked, setPicked] = useState<PickedImage | null>(null);
  const [dropImage, setDropImage] = useState(false);
  const [imgResult, setImgResult] = useState<{ id: number; status: string; mod: Mod | null } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false); // 글 확인이 몇 초 걸릴 수 있어 그동안 버튼에 알리고 두 번 올리지 않게 한다
  const allowPoll = !edit && boards.data?.find(b => b.code === board)?.allow_poll;

  const submit = async () => {
    setErr(null);
    if (!(await confirmPrecheck(`${title}\n${body}\n${options.join('\n')}`))) {
      return;
    }
    try {
      const out = edit
        ? await boardApi.edit(edit.id, title, body)
        : await boardApi.write({
            board, title, body,
            poll: allowPoll
              ? { options: options.map(o => o.trim()).filter(Boolean), closes_at: new Date(Date.now() + days * 86400_000).toISOString() }
              : null,
          });
      const imgOk = await sendImage(out.id);
      if (out.status === 'PUBLISHED' && imgOk) {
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

  /** 글이 저장된 뒤 이미지를 올리거나 지운다. 안내할 결과가 없으면 true */
  const sendImage = async (id: number): Promise<boolean> => {
    try {
      if (dropImage && !picked) {
        await boardApi.removeImage(id);
        return true;
      }
      if (!picked) {
        return true;
      }
      const out = await boardApi.uploadImage(id, picked);
      const st = out.image?.status ?? 'PUBLISHED';
      if (st === 'PUBLISHED') {
        return true;
      }
      setImgResult({ id, status: st, mod: out.image_moderation ?? null });
      return false;
    } catch (e) {
      if (e instanceof ApiError && e.code === 'MODERATION_BLOCKED') {
        const b = e.body as unknown as Mod;
        setImgResult({ id, status: 'BLOCKED', mod: { ...b, decision: 'BLOCK' } });
      } else {
        setImgResult({ id, status: 'ERROR', mod: null });
        setErr(`글은 올라갔지만 이미지는 올리지 못했어요: ${errMsg(e)}`);
      }
      return false;
    }
  };

  const choose = () =>
    pickImage()
      .then(img => { if (img) { setPicked(img); setDropImage(false); } })
      .catch(e => setErr(e instanceof Error ? e.message : errMsg(e)));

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
    <ScrollView contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      {!edit && (
        <View style={s.wrap}>
          {(boards.data ?? []).map(b => <Chip key={b.code} label={b.name} selected={board === b.code} onPress={() => setBoard(b.code)} />)}
        </View>
      )}
      <Field label="제목" value={title} onChangeText={setTitle} maxLength={100} testID="title" />
      <Field label="내용" value={draft.text} onChangeText={text => setDraft({ ...draft, text })} maxLength={5000} multiline testID="body"
        hint="익명이지만 특정인을 알아볼 수 있는 내용·연락처·비방은 올릴 수 없어요" />
      <StickerPicker selected={draft.sticker} onChange={sticker => setDraft({ ...draft, sticker })} disabled={busy} />
      {tooLong ? <Text style={s.error}>멍냥콘을 포함해 5000자까지 쓸 수 있어요.</Text> : null}
      <View style={{ gap: 8 }} testID="image-box">
        <Text style={s.label}>대표 이미지 (선택, 1장)</Text>
        {picked ? (
          <Image source={{ uri: picked.uri }} style={{ width: '100%', aspectRatio: 16 / 9, borderRadius: 12 }} resizeMode="cover" />
        ) : edit?.image && !dropImage ? (
          <PostImage image={edit.image} />
        ) : null}
        <Text style={s.sub}>JPG·PNG·WEBP, 5MB까지. 얼굴·연락처·QR·대화 캡처가 보이는 이미지는 올릴 수 없어요. 위치정보는 지워서 저장해요.</Text>
        <View style={s.row}>
          <Button title={picked || edit?.image ? '이미지 바꾸기' : '이미지 고르기'} kind="ghost" onPress={choose} testID="pick-image" />
          {(picked || (edit?.image && !dropImage)) ? (
            <Button title="이미지 빼기" kind="ghost" onPress={() => { setPicked(null); setDropImage(true); }} testID="drop-image" />
          ) : null}
        </View>
      </View>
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
            <Button title="고쳐서 다시 올리기" onPress={retryEdit} disabled={tooLong || !body.trim()} testID="retry" />
          )}
          {result.status === 'BLOCKED' && result.mod?.moderation_id ? <AppealBox moderationId={result.mod.moderation_id} /> : null}
          {result.status === 'REVIEW' && <Button title="확인" kind="ghost" onPress={() => { Alert.alert('검토 후 알려 드릴게요'); nav.pop(); }} />}
        </Card>
      ) : imgResult ? null : (
        <Button title={busy ? '올리는 중…' : edit ? '수정하기' : '올리기'} disabled={busy || !title.trim() || !body.trim() || tooLong} testID="submit"
          onPress={() => { setBusy(true); submit().finally(() => setBusy(false)); }} />
      )}
      {imgResult ? (
        <Card testID="image-result">
          {imgResult.status !== 'ERROR' ? <Text style={s.body}>{imageNotice(imgResult.status, imgResult.mod)}</Text> : null}
          {imgResult.status === 'BLOCKED' && imgResult.mod?.moderation_id ? <AppealBox moderationId={imgResult.mod.moderation_id} /> : null}
          {imgResult.status === 'BLOCKED' || imgResult.status === 'ERROR' ? (
            <Button title="다른 이미지로 다시 올리기" kind="ghost" testID="retry-image"
              onPress={() => pickImage().then(async img => {
                if (!img) return;
                setPicked(img);
                setErr(null);
                setImgResult(null);
                const out = await boardApi.uploadImage(imgResult.id, img).catch(e => { throw e; });
                const st = out.image?.status ?? 'PUBLISHED';
                if (st !== 'PUBLISHED') setImgResult({ id: imgResult.id, status: st, mod: out.image_moderation ?? null });
              }).catch(e => {
                if (e instanceof ApiError && e.code === 'MODERATION_BLOCKED') {
                  setImgResult({ id: imgResult.id, status: 'BLOCKED', mod: { ...(e.body as unknown as Mod), decision: 'BLOCK' } });
                } else {
                  setErr(e instanceof Error ? e.message : errMsg(e));
                }
              })} />
          ) : null}
          <Button title="글 보기" onPress={() => nav.replace('PostDetail', { id: imgResult.id })} testID="go-post" />
        </Card>
      ) : null}
      <ErrorText message={err} />
    </ScrollView>
  );
}
