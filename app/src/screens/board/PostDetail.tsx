// 글 상세: 본문·투표·공감·스크랩·댓글(답글 1단계)·작성자 차단(mute)·신고
import { useState } from 'react';
import { Alert, ScrollView, Text, TextInput, View } from 'react-native';

import { boardApi } from '../../api/board';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { askReport } from '../../community/ui/report';
import { Button, Card, Chip, color, ErrorText, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { ago } from './BoardHome';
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

export function PostDetail({ params }: { params: { id: number } }) {
  const nav = useNav();
  const { data: p, setData, error, reload } = useLoad(() => boardApi.post(params.id), [params.id]);
  const [text, setText] = useState('');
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

  const send = async () => {
    if (!(await confirmPrecheck(text.trim()))) {
      return;
    }
    act(
      () => boardApi.comment(p.id, text.trim(), replyTo?.id).then(() => { setText(''); setReplyTo(null); }).finally(reload),
      setErr,
    );
  };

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
        <ErrorText message={err} />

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
                <Text style={s.body}>{c.body}</Text>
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
      <View style={[s.row, { padding: 12 }]}>
        <TextInput style={[s.input, { flex: 1 }]} value={text} onChangeText={setText} maxLength={1000} placeholder="댓글을 남겨 보세요" testID="comment-input" />
        <Button title="등록" disabled={!text.trim()} onPress={send} testID="comment-send" />
      </View>
    </View>
  );
}

