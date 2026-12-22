// 글 상세: 본문·투표·공감·스크랩·댓글(답글 1단계)·작성자 차단(mute)·신고
import { useEffect, useRef, useState } from 'react';
import { Alert, Image, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { launchImageLibrary } from 'react-native-image-picker';
import { safetyApi } from '../../api/friends';
import { boardApi, PickedImage } from '../../api/board';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { askReport, REASONS } from '../../community/ui/report';
import { Button, Card, Chip, color, ErrorText, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { ago } from './BoardHome';
import { BoardStickerPicker, BoardText, commentBody, Sticker, StickerImage } from './BoardStickers';
import { PostImage } from '../../community/ui/PostImage';
import { imageNotice, moderationNotice } from './PostWrite';
import { confirmPrecheck } from './precheck';

function Poll({ post, onChange }: { post: S['PostDetail']; onChange: (p: S['PollOut']) => void }) {
  const poll = post.poll!;
  const [err, setErr] = useState<string | null>(null);
  const canVote = poll.my_vote == null && !poll.closed;
  return (
    <Card testID="poll">
      <Text style={s.sub}>{poll.closed ? '투표 마감' : `${new Date(poll.closes_at).toLocaleString('ko-KR')} 마감`}</Text>
      {poll.options.map(o => (
        <Button key={o.idx} kind={poll.my_vote === o.idx ? 'primary' : 'ghost'} disabled={!canVote} testID={`vote-${o.idx}`}
          title={o.votes == null ? o.label : `${o.label} · ${o.votes}표 (${poll.total ? Math.round((o.votes / poll.total) * 100) : 0}%)`}
          onPress={() => act(async () => onChange(await boardApi.vote(post.id, o.idx)), setErr)} />
      ))}
      {canVote ? <Text style={s.sub}>투표하면 결과를 볼 수 있어요</Text> : null}
      <ErrorText message={err} />
    </Card>
  );
}

const emojis = Array.from('😂🤣🥹😭😅😍🥰😘😎🤔😮😱😡🙄🫠🤯👍👎👏🙏🙌🫶💪👌💙💕🔥✨🎉💯🐶🐱');

export function PostDetail({ params }: { params: { id: number } }) {
  const nav = useNav();
  const { data: p, setData, error, reload } = useLoad(() => boardApi.post(params.id), [params.id]);
  const [text, setText] = useState('');
  const [cursorRange, setCursorRange] = useState<{ start: number; end: number }>();
  const selection = useRef({ start: 0, end: 0 });
  const [panel, setPanel] = useState<'menu' | 'emoji' | 'stickers' | null>(null);
  const [focused, setFocused] = useState(false);
  const [inputHeight, setInputHeight] = useState(24);
  const [sticker, setSticker] = useState<Sticker | null>(null);
  const [media, setMedia] = useState<(PickedImage & { release?: () => void }) | null>(null);
  const [reporting, setReporting] = useState<number | null>(null);
  const [notice, setNotice] = useState('');
  useEffect(() => () => media?.release?.(), [media]);
  const [pending, setPending] = useState<number | null>(null);
  useEffect(() => {
    if (!pending) return;
    let active = true;
    let attempts = 0;
    const timer = setInterval(async () => {
      if (++attempts >= 10) clearInterval(timer);
      const mine = await boardApi.myComments().catch(() => []);
      const current = mine.find(item => item.id === pending);
      if (!active || !current || current.status === 'PENDING') return;
      clearInterval(timer);
      setPending(null);
      setNotice(current.status === 'PUBLISHED' ? '' : moderationNotice(current.status, current.moderation));
      if (current.status === 'PUBLISHED') reload();
    }, 3000);
    return () => { active = false; clearInterval(timer); };
  }, [pending, reload]);
  const body = commentBody(text, sticker);
  const [sending, setSending] = useState(false);
  const [replyTo, setReplyTo] = useState<S['CommentOut'] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  if (!p) {
    return error ? <View style={s.pad}><ErrorText message={error} /></View> : <Loading />;
  }

  const muteAuthor = (commentId?: number) =>
    Alert.alert('이 사람의 글을 그만 볼까요?', '앞으로 이 사람의 새 글·댓글과 이 글의 댓글이 보이지 않아요. 누군지는 알려 드리지 않아요.', [
      { text: '취소', style: 'cancel' },
      { text: '차단', style: 'destructive', onPress: () => act(() => boardApi.mute(p.id, commentId), setErr, commentId ? reload : nav.pop) },
    ]);

  const commentMenu = (c: S['CommentOut']) =>
    Alert.alert('댓글', undefined, c.is_mine
      ? [{ text: '삭제', style: 'destructive', onPress: () => act(() => boardApi.removeComment(c.id), setErr, reload) }, { text: '닫기', style: 'cancel' }]
      : [
          { text: '답글 달기', onPress: () => setReplyTo(c.parent_id ? null : c) },
          { text: '신고', onPress: () => askReport('COMMENT', c.id, reload) },
          { text: '이 사람 차단', onPress: () => muteAuthor(c.id) },
          { text: '닫기', style: 'cancel' },
        ]);

  const addEmoji = (emoji: string) => {
    const { start, end } = selection.current;
    const next = text.slice(0, start) + emoji + text.slice(end);
    if (next.length > 1000) return;
    setText(next);
    const cursor = Math.min(start, text.length) + emoji.length;
    selection.current = { start: cursor, end: cursor };
    setCursorRange(selection.current);
  };

  const pick = async () => {
    setPanel(null);
    const result = await launchImageLibrary({
      mediaType: 'photo', selectionLimit: 1, restrictMimeTypes: ['image/jpeg', 'image/png', 'image/webp', 'image/gif'],
    });
    if (result.didCancel) return;
    const file = result.assets?.[0];
    if (!file?.uri) throw new Error('사진을 읽을 수 없어요.');
    if ((file.fileSize ?? 0) > 5 * 1024 * 1024) {
      (file as { release?: () => void }).release?.();
      setNotice('5MB 이하 파일을 선택해 주세요.');
      return;
    }
    setNotice('');
    setMedia({ ...file, uri: file.uri });
    setSticker(null);
  };

  const send = async () => {
    if (sending || (!body && !media) || body.length > 1000) return;
    setPanel(null);
    setSending(true);
    setErr(null);
    setNotice('');
    try {
      if (body && !(await confirmPrecheck(body))) return;
      await act(async () => {
        const result = media ? await boardApi.commentMedia(p.id, body, media, replyTo?.id)
          : await boardApi.comment(p.id, body, replyTo?.id);
        setPending(result.status === 'PENDING' ? result.id : null);
        setNotice(result.status === 'PUBLISHED' ? '' : '검사 후 공개돼요. 내 댓글에서 결과를 확인해 주세요.');
        setMedia(null);
        selection.current = { start: 0, end: 0 };
        setInputHeight(24); setCursorRange(undefined);
        setText(current => current === text ? '' : current);
        setSticker(current => current === sticker ? null : current);
        setReplyTo(null);
      }, setErr, reload);
    } finally {
      setSending(false);
    }
  };

  const disabled = sending || (!body && !media) || body.length > 1000;
  return (
    <View style={s.screen}>
      <ScrollView contentContainerStyle={s.pad}>
        <Text style={s.sub}>{p.author_label} · {ago(p.created_at)}{p.edited ? ' · 수정됨' : ''} · 조회 {p.view_count}</Text>
        <Text style={s.h1}>{p.title}</Text>
        <PostImage image={p.image?.status === 'PUBLISHED' || p.is_mine ? p.image : null} testID="post-image" />
        {p.is_mine && p.image && p.image.status !== 'PUBLISHED' ? (
          <Text style={s.sub}>{imageNotice(p.image.status, p.image_moderation)}</Text>
        ) : null}
        <Text style={s.body}>{p.body}</Text>
        {p.moderation && p.status !== 'PUBLISHED' ? <Text style={s.sub}>{moderationNotice(p.status, p.moderation)}</Text> : null}
        {p.poll ? <Poll post={p} onChange={poll => setData({ ...p, poll })} /> : null}
        <View style={s.row}>
          <Chip label={`공감 ${p.like_count}`} selected={p.liked} testID="like"
            onPress={() => act(async () => {
              const r = await boardApi.like('posts', p.id, !p.liked);
              setData({ ...p, liked: !p.liked, like_count: r.like_count });
            }, setErr)} />
          <Chip label={p.bookmarked ? '스크랩됨' : '스크랩'} selected={p.bookmarked} testID="bookmark"
            onPress={() => act(async () => {
              await boardApi.bookmark(p.id, !p.bookmarked);
              setData({ ...p, bookmarked: !p.bookmarked });
            }, setErr)} />
          <View style={{ flex: 1 }} />
          {p.is_mine ? (
            <>
              <Button title="수정" kind="ghost" onPress={() => nav.push('PostWrite', { edit: p })} />
              <Button title="삭제" kind="ghost" onPress={() => act(() => boardApi.remove(p.id), setErr, nav.pop)} />
            </>
          ) : (
            <>
              <Button title="신고" kind="ghost" onPress={() => askReport('POST', p.id, nav.pop)} />
              <Button title="차단" kind="ghost" onPress={() => muteAuthor()} />
            </>
          )}
        </View>


        <Text style={s.h2}>댓글 {p.comment_count}</Text>
        {p.comments.map(c => (
          <View key={c.id} style={{ marginLeft: c.parent_id ? 20 : 0 }} testID={`comment-${c.id}`}>
            {c.deleted ? (
              <Text style={s.sub}>삭제된 댓글이에요</Text>
            ) : (
              <Card onPress={() => commentMenu(c)}>
                <Text style={[s.sub, c.author_label === '작성자' && { color: color.primary }]}>
                  {c.author_label} · {ago(c.created_at)}{c.like_count ? ` · 공감 ${c.like_count}` : ''}
                </Text>
                <BoardText text={c.image && c.body === '[첨부 이미지]' ? null : c.body} />
                {c.image && <PostImage comment image={c.image} style={{ width: 176, maxWidth: '100%' }} />}
              </Card>
            )}
            {!c.deleted && !c.is_mine && (
              <View style={s.wrap}>
                {!c.parent_id && <Button title="답글" kind="ghost" onPress={() => setReplyTo(c)} />}
                <Button title={reporting === c.id ? '신고 취소' : '댓글 신고'} kind="ghost"
                  onPress={() => setReporting(reporting === c.id ? null : c.id)} />
              </View>
            )}
            {reporting === c.id && !c.deleted && !c.is_mine && (
              <Card>
                <Text style={s.sub}>{c.image ? '사유를 선택하면 댓글과 첨부 파일이 함께 신고돼요.' : '사유를 선택하면 댓글이 신고돼요.'}</Text>
                <View style={s.wrap}>
                  {REASONS.map(([code, label]) => (
                    <Button key={code} title={label} kind="ghost" onPress={() => {
                      setReporting(null);
                      act(() => safetyApi.report('COMMENT', String(c.id), code), setErr, () => {
                        setNotice('댓글을 신고했어요.');
                        reload();
                      });
                    }} />
                  ))}
                </View>
              </Card>
            )}
          </View>
        ))}
      </ScrollView>
      {replyTo ? (
        <View style={[s.row, { paddingHorizontal: 12 }]}>
          <Text style={[s.sub, { flex: 1 }]}>{replyTo.author_label}에게 답글</Text>
          <Button title="취소" kind="ghost" onPress={() => setReplyTo(null)} />
        </View>
      ) : null}
      <View style={styles.composer}>
        <ErrorText message={err} />
        {!!notice && <Text style={s.sub}>{notice}</Text>}
        {panel && (
          <View style={styles.tray}>
            <View style={s.row}>
              <Chip label="사진 · GIF" onPress={() => act(pick, setErr)} />
              <Chip label="이모지" selected={panel === 'emoji'} onPress={() => setPanel('emoji')} />
              <Chip label="멍냥콘" selected={panel === 'stickers'} onPress={() => setPanel('stickers')} />
            </View>
            {panel === 'emoji' && (
              <ScrollView style={{ maxHeight: 170 }} contentContainerStyle={styles.emojis} keyboardShouldPersistTaps="handled">
                {emojis.map(emoji => (
                  <Pressable key={emoji} accessibilityRole="button" accessibilityLabel={`${emoji} 넣기`}
                    onPress={() => addEmoji(emoji)} style={styles.emojiButton}>
                    <Text style={styles.emoji}>{emoji}</Text>
                  </Pressable>
                ))}
              </ScrollView>
            )}
            {panel === 'stickers' && (
              <BoardStickerPicker selected={sticker} onChange={item => {
                setSticker(item);
                setMedia(null);
                setPanel(null);
              }} />
            )}
          </View>
        )}
        {(media || sticker) && (
          <View style={s.row}>
            {media && <Image source={{ uri: media.uri }} accessibilityLabel="댓글 첨부 미리보기" style={styles.preview} resizeMode="contain" />}
            {sticker && <StickerImage sticker={sticker} small />}
            <Text style={[s.sub, { flex: 1 }]}>{sticker?.label ?? '5MB 이하 · GIF 최대 60프레임. 검사 후 공개돼요.'}</Text>
            <Button title="첨부 빼기" kind="ghost" disabled={sending} onPress={() => { setMedia(null); setSticker(null); }} />
          </View>
        )}
        {body.length > 1000 && <ErrorText message="멍냥콘을 포함해 1,000자까지 등록할 수 있어요." />}
        <View style={[styles.bar, focused && { borderColor: color.primary }]}>
          <Pressable accessibilityRole="button" accessibilityLabel={panel ? '첨부 닫기' : '첨부 열기'}
            accessibilityState={{ expanded: !!panel }} testID="comment-add" disabled={sending}
            style={[styles.circle, panel && styles.active]} onPress={() => setPanel(panel ? null : 'menu')}>
            <Text style={styles.plus}>{panel ? '×' : '+'}</Text>
          </Pressable>
          <TextInput selection={cursorRange} style={[styles.input, { height: text ? inputHeight : 24 }]}
            value={text} editable={!sending} onChangeText={value => { setText(value); setCursorRange(undefined); }} maxLength={1000} multiline
            onSelectionChange={event => { selection.current = event.nativeEvent.selection; }}
            onContentSizeChange={event => setInputHeight(Math.min(108, Math.max(24, event.nativeEvent.contentSize.height)))}
            blurOnSubmit={Platform.OS === 'web'} onSubmitEditing={send}
            onBlur={() => setFocused(false)} onFocus={() => { setFocused(true); setPanel(null); setCursorRange(undefined); }} placeholder={replyTo ? '답글을 입력하세요' : '댓글을 입력하세요'}
            placeholderTextColor={color.sub} testID="comment-input" />
          <Pressable accessibilityRole="button" accessibilityLabel="댓글 전송" disabled={disabled}
            onPress={send} testID="comment-send" style={[styles.circle, { backgroundColor: disabled ? '#D1D5DB' : color.primary }]}>
            <Text style={styles.arrow}>↑</Text>
          </Pressable>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  composer: { padding: 12, gap: 8 },
  tray: { gap: 10, padding: 10, borderRadius: 18, borderWidth: 1, borderColor: color.line },
  emojis: { flexDirection: 'row', flexWrap: 'wrap' },
  emojiButton: { width: '12.5%', height: 40, alignItems: 'center', justifyContent: 'center' },
  emoji: { fontSize: 23 },
  preview: { width: 72, height: 72, borderRadius: 12 },
  bar: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 6, borderRadius: 26, borderColor: '#D9DFE8', borderWidth: 1 },
  circle: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 19, backgroundColor: color.chip },
  active: { backgroundColor: '#E3E9FF' },
  plus: { color: color.text, fontSize: 26, lineHeight: 30 },
  arrow: { color: '#fff', fontSize: 23, fontWeight: '700', lineHeight: 28 },
  input: { flex: 1, outlineColor: 'transparent', padding: 0, fontSize: 16, lineHeight: 24, color: color.text },
});
