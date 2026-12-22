// 내 활동: 내 글(검증 상태·이의 제기) · 내 댓글 · 스크랩 · 게시판 차단 관리
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { boardApi } from '../../api/board';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, Empty, ErrorText, Loading, s } from '../../community/ui/kit';
import { act, useLoad } from '../../community/ui/useLoad';
import { PostRow } from './BoardHome';
import { BoardText } from './BoardStickers';
import { AppealBox, moderationNotice } from './PostWrite';

type Tab = 'posts' | 'comments' | 'bookmarks' | 'mutes';

export function MyBoard() {
  const nav = useNav();
  const [tab, setTab] = useState<Tab>('posts');
  const posts = useLoad(() => boardApi.myPosts(), []);
  const comments = useLoad(() => boardApi.myComments(), []);
  const marks = useLoad(() => boardApi.bookmarks(), []);
  const mutes = useLoad(() => boardApi.mutes(), []);
  const [err, setErr] = useState<string | null>(null);
  const cur = { posts, comments, bookmarks: marks, mutes }[tab];

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <View style={s.wrap}>
        {([['posts', '내 글'], ['comments', '내 댓글'], ['bookmarks', '스크랩'], ['mutes', '차단 관리']] as [Tab, string][]).map(([k, l]) => (
          <Chip key={k} label={l} selected={tab === k} onPress={() => setTab(k)} />
        ))}
      </View>
      <ErrorText message={cur.error ?? err} />
      {cur.loading && <Loading />}

      {tab === 'posts' && (posts.data ?? []).map(p => (
        <Card key={p.id} onPress={p.status === 'PUBLISHED' ? () => nav.push('PostDetail', { id: p.id }) : undefined}>
          <Text style={s.h2}>{p.title}</Text>
          {p.status !== 'PUBLISHED' && <Text style={s.sub}>{moderationNotice(p.status, p.moderation)}</Text>}
          {p.status === 'BLOCKED' && p.moderation?.moderation_id ? <AppealBox moderationId={p.moderation.moderation_id} /> : null}
        </Card>
      ))}
      {tab === 'comments' && (comments.data ?? []).map(c => (
        <Card key={c.id} onPress={() => nav.push('PostDetail', { id: c.post_id })}>
          <BoardText text={c.body} />
          {c.status !== 'PUBLISHED' && <Text style={s.sub}>{moderationNotice(c.status, c.moderation)}</Text>}
          {c.status === 'BLOCKED' && c.moderation?.moderation_id ? <AppealBox moderationId={c.moderation.moderation_id} /> : null}
        </Card>
      ))}
      {tab === 'bookmarks' && (marks.data ?? []).map(p => <PostRow key={p.id} p={p} onPress={() => nav.push('PostDetail', { id: p.id })} />)}
      {tab === 'mutes' && mutes.data && (
        <Card>
          <Text style={s.body}>게시판에서 차단한 사람 {mutes.data.count}명 / 최대 {mutes.data.max}명</Text>
          <Text style={s.sub}>누구를 차단했는지는 보여 드리지 않아요. 전체 해제만 할 수 있어요.</Text>
          <Button title="전체 해제" kind="ghost" disabled={!mutes.data.count}
            onPress={() => act(() => boardApi.clearMutes(), setErr, mutes.reload)} />
        </Card>
      )}
      {!cur.loading && tab !== 'mutes' && !(cur.data as unknown[] | null)?.length && <Empty text="아직 없어요" />}
    </ScrollView>
  );
}
