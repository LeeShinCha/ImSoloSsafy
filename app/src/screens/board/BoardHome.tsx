// 게시판 홈: 게시판 고르기 · 최신/인기 · 검색. 작성자는 보이지 않는다.
import { useState } from 'react';
import { FlatList, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { boardApi } from '../../api/board';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, color, Empty, ErrorText, Loading, s } from '../../community/ui/kit';
import { PostImage } from '../../community/ui/PostImage';
import { act, useLoad } from '../../community/ui/useLoad';

import { DailyBalance } from './Poll';

export function ago(iso: string) {
  const m = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (m < 1) return '방금';
  if (m < 60) return `${m}분 전`;
  if (m < 1440) return `${Math.floor(m / 60)}시간 전`;
  return new Date(iso).toLocaleDateString('ko-KR');
}

export function PostRow({ p, onPress }: { p: S['PostSummary']; onPress: () => void }) {
  return (
    <Card onPress={onPress} testID={`post-${p.id}`}>
      <View style={[s.row, styles.post]}>
        <View style={styles.postText}>
          <Text style={s.h2} numberOfLines={2}>{p.title}</Text>
          <Text style={s.sub}>
            {p.has_poll ? '투표 · ' : ''}{ago(p.created_at)} · 공감 {p.like_count} · 댓글 {p.comment_count} · 조회 {p.view_count}{p.is_mine ? ' · 내 글' : ''}
          </Text>
        </View>
        {p.image ? <PostImage image={p.image} style={styles.thumb} /> : null}
      </View>
    </Card>
  );
}

export function BoardHome({ postsOnly = false }: { postsOnly?: boolean } = {}) {
  const nav = useNav();
  const boards = useLoad(() => boardApi.boards(), []);
  const [board, setBoard] = useState<string | undefined>();
  const [sort, setSort] = useState<'new' | 'hot'>('new');
  const [q, setQ] = useState('');
  const [query, setQuery] = useState('');
  const list = useLoad(() => boardApi.posts({ board, sort, q: query || undefined }), [board, sort, query]);
  const [more, setMore] = useState<S['PostSummary'][]>([]);
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const reset = (fn: () => void) => { setMore([]); setDone(false); fn(); };
  const posts = [...(list.data ?? []), ...more];

  return (
    <View style={s.screen}>
      {!postsOnly && <Text style={[s.h1, styles.title]}>익명 게시판</Text>}
      <View style={[s.row, styles.top]}>
        <TextInput placeholderTextColor={color.sub} style={[s.input, styles.search]} placeholder="검색" accessibilityLabel="글 검색" value={q} onChangeText={setQ}
          returnKeyType="search" onSubmitEditing={() => reset(() => setQuery(q.trim()))} testID="search" />
        <Button title="글쓰기" onPress={() => nav.push('PostWrite', { board: board ?? 'FREE' })} testID="write" />
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.boards} contentContainerStyle={[s.row, styles.boardsRow]}>
        <Chip view label="전체" selected={!board} onPress={() => reset(() => setBoard(undefined))} />
        {(boards.data ?? []).map(b => (
          <Chip key={b.code} view label={b.name} selected={board === b.code} onPress={() => reset(() => setBoard(b.code))} testID={`board-${b.code}`} />
        ))}
      </ScrollView>
      <View style={[s.row, styles.sorts]}>
        {([['new', '최신'], ['hot', '인기 (7일)']] as const).map(([key, name]) => (
          <Pressable key={key} accessibilityRole="button" aria-pressed={sort === key} testID={key === 'hot' ? 'sort-hot' : undefined}
            onPress={() => reset(() => setSort(key))} style={styles.sort}>
            <Text style={[s.sub, sort === key && styles.sortOn]}>{name}</Text>
          </Pressable>
        ))}
        <View style={styles.postText} />
        <Button title="내 활동" kind="quiet" onPress={() => nav.push('MyBoard')} />
      </View>
      <FlatList
        data={posts}
        keyExtractor={p => String(p.id)}
        contentContainerStyle={[s.pad, styles.list]}
        onRefresh={() => reset(list.reload)}
        refreshing={false}
        ListHeaderComponent={<>{!postsOnly && !query && (!board || board === 'BALANCE') && <DailyBalance />}<ErrorText message={list.error ?? err} />{list.loading && <Loading />}</>}
        renderItem={({ item }) => <PostRow p={item} onPress={() => nav.push('PostDetail', { id: item.id })} />}
        ListEmptyComponent={list.loading || (!postsOnly && !query && board === 'BALANCE') ? undefined : <Empty text={query ? '검색 결과가 없어요' : '아직 글이 없어요'} />}
        onEndReached={() => {
          if (sort === 'new' && !done && posts.length >= 20) {
            act(async () => {
              const page = await boardApi.posts({ board, sort, q: query || undefined, before: posts[posts.length - 1].id });
              setMore(m => [...m, ...page]);
              if (page.length < 20) setDone(true);
            }, setErr);
          }
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  title: { paddingHorizontal: 20, paddingTop: 16 },
  top: { paddingHorizontal: 20, paddingTop: 8 },
  search: { flex: 1 },
  boards: { flexGrow: 0, flexShrink: 0 },
  boardsRow: { paddingHorizontal: 20, paddingTop: 14, paddingBottom: 4 },
  sorts: { paddingHorizontal: 20, gap: 4 },
  sort: { paddingRight: 12, paddingVertical: 12 },
  sortOn: { color: color.text, fontWeight: '700' },
  list: { paddingTop: 0, gap: 0 },
  post: { gap: 14 },
  postText: { flex: 1, gap: 3 },
  thumb: { width: 68, height: 68, aspectRatio: 1, borderRadius: 14 },
});
