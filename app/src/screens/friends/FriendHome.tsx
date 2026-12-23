// 친구 탭: 추천(검색) · 내 친구 · 받은 신청 · 지금 친구 구함 · 친구 소개
import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { Alert, FlatList, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { friendsApi } from '../../api/friends';
import type { S } from '../../api/http';
import { useNav } from '../../community/Stack';
import { Button, Card, Chevron, Chip, color, Empty, ErrorText, Loading, s, Tabs } from '../../community/ui/kit';
import { act, errMsg, useLoad } from '../../community/ui/useLoad';
import { CAMPUSES, label, MEET_MODES, PURPOSES, REASONS, RELATIONSHIPS, TIME_SLOTS, toggle } from './labels';

type Tab = 'search' | 'friends' | 'inbox' | 'gatherings' | 'intros';
const TABS: [Tab, string][] = [
  ['search', '추천'], ['friends', '내 친구'], ['inbox', '받은 신청'], ['gatherings', '지금 친구 구함'], ['intros', '친구 소개'],
];
const FINDER_TABS: [Tab, string][] = [['search', '글목록'], ['inbox', '받은 신청']];

export function FriendCardView({ c, onPress, listing = false }: { c: S['FriendCard']; onPress?: () => void; listing?: boolean }) {
  return (
    <Card onPress={onPress} testID={`card-${c.user_id}`}>
      <FriendCardContent c={c} listing={listing} />
    </Card>
  );
}

function FriendCardContent({ c, listing = false, showActivities = true }: {
  c: S['FriendCard']; listing?: boolean; showActivities?: boolean;
}) {
  const body = listing ? c.listing_body ?? c.bio : c.bio;
  const tags = [...(showActivities ? c.activities.map(a => a.label) : []), ...c.tags.map(t => `#${t}`)];
  return (
    <>
      {!listing && <Text style={s.h2}>{c.display_name}</Text>}
      <Text style={s.sub}>
        {[listing && c.display_name, c.campus && label(CAMPUSES, c.campus), c.area, c.meet_mode && label(MEET_MODES, c.meet_mode)].filter(Boolean).join(' · ')}
      </Text>
      {body ? <Text style={s.body}>{body}</Text> : null}
      {c.time_slots.length > 0 && <Text style={s.sub}>{c.time_slots.map(slot => label(TIME_SLOTS, slot)).join(' · ')}에 시간이 돼요</Text>}
      {tags.length ? <Text style={s.sub}>{tags.join('  ')}</Text> : null}
      {c.matching_choices != null && <Text style={s.sub}>고른 조건 중 {c.matching_choices}개가 맞아요</Text>}
      {c.reasons.length ? <Text style={finderStyles.reason}>{c.reasons.map(code => label(REASONS, code)).join(' · ')}</Text> : null}
    </>
  );
}

/** 12월 30일 (수) 오후 4:30 */
export const whenText = (iso: string) =>
  new Date(iso).toLocaleString('ko-KR', { month: 'long', day: 'numeric', weekday: 'short', hour: 'numeric', minute: '2-digit' });

type SearchSort = 'recommended' | 'latest';
type FriendQuery = Parameters<typeof friendsApi.search>[0];
const SEARCH_SORTS: [SearchSort, string][] = [['recommended', '추천순'], ['latest', '최신순']];

const FILTER_NAMES: Record<string, string> = {
  activities: '관심사', time_slots: '시간대', campuses: '지역', meet_mode: '만남 방식',
};

function FilterGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={s.field} accessibilityLabel={title}>
      <Text style={s.label}>{title}</Text>
      <View style={s.wrap}>{children}</View>
    </View>
  );
}

function SearchTab({ titleOnly }: { titleOnly: boolean }) {
  const acts = useLoad(() => friendsApi.activities(), []);
  const [activities, setActivities] = useState<string[]>([]);
  const [slots, setSlots] = useState<string[]>([]);
  const [campuses, setCampuses] = useState<string[]>([]);
  const [mode, setMode] = useState<string | undefined>();
  const [sort, setSort] = useState<SearchSort>('recommended');
  const [filtersOpen, setFiltersOpen] = useState(false); // 사람이 먼저 보이게 접어 둔다
  const query = useMemo(() => ({ activities, time_slots: slots, campuses, meet_mode: mode, sort }),
    [activities, slots, campuses, mode, sort]);
  const filterCount = activities.length + slots.length + campuses.length + Number(!!mode);
  const filters = (
    <>
      <View style={finderStyles.tools}>
        <Pressable accessibilityRole="button" accessibilityLabel={filterCount ? `필터 ${filterCount}개 선택됨` : '필터'}
          aria-expanded={filtersOpen} style={[s.chip, finderStyles.filterToggle, filterCount > 0 && s.chipView]}
          onPress={() => setFiltersOpen(open => !open)}>
          <Text style={[s.chipText, filterCount > 0 && s.chipTextView]}>필터{filterCount ? ` ${filterCount}` : ''}</Text>
          <Chevron open={filtersOpen} />
        </Pressable>
        <View accessibilityLabel="정렬" style={s.row}>
          {SEARCH_SORTS.map(([code, name]) => (
            <Pressable key={code} accessibilityRole="button" aria-pressed={sort === code} style={finderStyles.sortOption}
              onPress={() => setSort(code)}>
              <Text style={[s.sub, sort === code && finderStyles.sortOn]}>{name}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      {filtersOpen && (
        <View style={finderStyles.filters}>
          <FilterGroup title="관심사">
            {(acts.data ?? []).map(a => (
              <Chip key={a.code} label={a.label} selected={activities.includes(a.code)}
                onPress={() => setActivities(current => toggle(current, a.code))} />
            ))}
          </FilterGroup>
          <FilterGroup title="시간대">
            {TIME_SLOTS.map(([code, name]) => (
              <Chip key={code} label={name} selected={slots.includes(code)}
                onPress={() => setSlots(current => toggle(current, code))} />
            ))}
          </FilterGroup>
          <FilterGroup title="지역 · 캠퍼스 기준">
            {CAMPUSES.map(([code, name]) => (
              <Chip key={code} label={name} selected={campuses.includes(code)}
                onPress={() => setCampuses(current => toggle(current, code))} />
            ))}
          </FilterGroup>
          <FilterGroup title="만남 방식">
            {MEET_MODES.map(([code, name]) => (
              <Chip key={code} label={name} selected={mode === code}
                onPress={() => setMode(current => current === code ? undefined : code)} />
            ))}
          </FilterGroup>
          {filterCount > 0 && <Button title="필터 초기화" kind="ghost" onPress={() => {
            setActivities([]);
            setSlots([]);
            setCampuses([]);
            setMode(undefined);
          }} />}
          <ErrorText message={acts.error} />
        </View>
      )}
    </>
  );
  return <SearchResults query={query} filters={filters} titleOnly={titleOnly} />;
}

function SearchResults({ query, filters, titleOnly }: { query: FriendQuery; filters: ReactNode; titleOnly: boolean }) {
  const nav = useNav();
  const [loaded, setLoaded] = useState<{ query: FriendQuery; result: S['SearchOut']; samples: S['FriendCard'][] } | null>(null);
  const [failure, setFailure] = useState<{ query: FriendQuery; message: string } | null>(null);
  const [expanded, setExpanded] = useState<{ query: FriendQuery; id: string } | null>(null);
  const loadingMore = useRef<FriendQuery | null>(null);

  const participationRequired = loaded?.result.participation_required ?? false;
  useEffect(() => {
    if (participationRequired) return;
    let active = true;
    async function load() {
      try {
        const result = await friendsApi.search(query);
        const samples = result.participation_required ? await friendsApi.demoFriends() : [];
        if (active) setLoaded({ query, result, samples });
      } catch (cause) {
        if (active) setFailure({ query, message: errMsg(cause) });
      }
    }
    load();
    return () => {
      active = false;
      if (loadingMore.current === query) loadingMore.current = null;
    };
  }, [participationRequired, query]);

  const current = loaded?.query === query ? loaded.result : null;
  const error = failure?.query === query ? failure.message : null;
  const loading = !participationRequired && !current && !error;
  const samples = loaded?.samples ?? [];
  const preview = samples.length > 0;
  if (participationRequired && !preview) {
    return (
      <View style={s.pad}>
        <Text style={s.h2}>친구 찾기에 참여하면 목록을 볼 수 있어요</Text>
        <Text style={s.sub}>내 친구 프로필은 익명 이름으로 공개돼요.</Text>
        <Button title="내 친구 프로필 만들기" onPress={() => nav.push('FriendProfileEdit')} />
      </View>
    );
  }
  const items = preview ? filterExamples(samples, query) : current?.items ?? [];
  return (
    <FlatList
      data={items}
      keyExtractor={c => c.user_id}
      contentContainerStyle={s.pad}
      ListHeaderComponent={<>{filters}<ErrorText message={error} />{loading && <Loading />}</>}
      renderItem={({ item }) => {
        const open = () => nav.push('FriendDetail', { userId: item.user_id });
        if (!titleOnly) return <FriendCardView c={item} onPress={open} />;
        const isOpen = expanded?.query === query && expanded.id === item.user_id;
        const about = [item.display_name, item.campus && label(CAMPUSES, item.campus), ...item.activities.map(a => a.label)].filter(Boolean).join(' · ');
        return (
          <View style={s.card}>
            <Pressable accessibilityRole="button" aria-expanded={isOpen}
              style={[s.row, finderStyles.listingHeading]}
              testID={`card-${item.user_id}`}
              onPress={() => setExpanded(isOpen ? null : { query, id: item.user_id })}>
              <View style={finderStyles.listingTitle}>
                <Text style={s.h2}>{item.title ?? '같이 활동할 친구를 찾아요'}</Text>
                {!isOpen && <Text style={s.sub} numberOfLines={1}>{about}</Text>}
              </View>
              <Chevron open={isOpen} />
            </Pressable>
            {isOpen && <>
              <FriendCardContent c={item} listing />
              {!preview && <View style={s.row}><Button title="친구 프로필 보기" kind="ghost" onPress={open} /></View>}
            </>}
          </View>
        );
      }}
      ListEmptyComponent={loading ? undefined : (
        <View>
          <Empty text="조건에 맞는 친구가 없어요" />
          {(current?.relax ?? []).map(r => (
            <Text key={r.remove} style={s.sub}>‘{FILTER_NAMES[r.remove] ?? r.remove}’ 조건을 빼면 {r.result_count}명이 있어요</Text>
          ))}
        </View>
      )}
      onEndReached={current?.next_cursor ? async () => {
        if (!current?.next_cursor || loadingMore.current === query) return;
        loadingMore.current = query;
        try {
          const page = await friendsApi.search({ ...query, cursor: current.next_cursor });
          setLoaded(previous => previous?.query === query
            ? { ...previous, result: { ...page, items: [...previous.result.items, ...page.items] } }
            : previous);
          setFailure(previous => previous?.query === query ? null : previous);
        } catch (cause) {
          if (loadingMore.current === query) setFailure({ query, message: errMsg(cause) });
        } finally {
          if (loadingMore.current === query) loadingMore.current = null;
        }
      } : undefined}
    />
  );
}

function filterExamples(samples: S['FriendCard'][], query: FriendQuery) {
  const { activities = [], campuses = [], time_slots = [], meet_mode, sort } = query;
  const matches = samples.flatMap(card => {
    const interests = card.activities.filter(a => activities.includes(a.code)).length;
    const times = card.time_slots.filter(t => time_slots.includes(t)).length;
    const region = campuses.includes(card.campus ?? '');
    const mode = !!meet_mode && [meet_mode, 'BOTH'].includes(card.meet_mode ?? '');
    if ((activities.length && !interests) || (time_slots.length && !times) ||
        (campuses.length && !region) || (meet_mode && !mode)) return [];
    return [{ ...card, matching_choices: sort === 'recommended' ? interests + times + Number(region) + Number(mode) : null }];
  });
  // 예시는 최신 글부터 전달된다. 추천 점수가 같으면 같은 순서를 유지한다.
  return sort === 'recommended'
    ? matches.sort((a, b) => (b.matching_choices ?? 0) - (a.matching_choices ?? 0))
    : matches;
}

function FriendsTab({ introduce = false }: { introduce?: boolean }) {
  const nav = useNav();
  const { data, error, loading } = useLoad(() => friendsApi.friends(), []);
  return (
    <FlatList
      data={data ?? []}
      keyExtractor={c => c.user_id}
      contentContainerStyle={s.pad}
      ListHeaderComponent={<>
        {introduce && <Text style={s.h2}>소개할 친구를 골라 주세요</Text>}
        <ErrorText message={error} />{loading && <Loading />}
      </>}
      renderItem={({ item }) => <FriendCardView c={item} onPress={() => {
        const params = { userId: item.user_id, name: item.display_name };
        if (introduce) nav.push('IntroWrite', { ...params, purpose: 'DATING' });
        else nav.push('Chat', params);
      }} />}
      ListEmptyComponent={loading ? undefined : <Empty text="아직 친구가 없어요. 추천에서 신청해 보세요" />}
    />
  );
}

function InboxTab() {
  const nav = useNav();
  const [err, setErr] = useState<string | null>(null);
  const inbox = useLoad(() => friendsApi.requests('inbox'), []);
  return (
    <ScrollView contentContainerStyle={s.pad}>
      <ErrorText message={inbox.error ?? err} />
      {inbox.loading && <Loading />}
      {(inbox.data ?? []).filter(r => r.status === 'PENDING').map(r => (
        <Card key={r.id} testID={`req-${r.id}`} onPress={() => nav.push('FriendDetail', { userId: r.from_user_id })}>
          <Text style={s.h2}>{r.other?.display_name ?? '친구 신청'}</Text>
          {r.message ? <Text style={s.body}>“{r.message}”</Text> : null}
          <View style={s.row}>
            <Button title="수락" kind="love" onPress={() => act(() => friendsApi.respond(r.id, 'accept'), setErr, inbox.reload)} />
            <Button title="거절" kind="ghost" onPress={() => act(() => friendsApi.respond(r.id, 'decline'), setErr, inbox.reload)} />
          </View>
        </Card>
      ))}
      {!inbox.loading && !(inbox.data ?? []).some(r => r.status === 'PENDING') && <Empty text="받은 신청이 없어요" />}
    </ScrollView>
  );
}

function GatheringsTab() {
  const nav = useNav();
  const { data, error, loading } = useLoad(() => friendsApi.gatherings(), []);
  return (
    <FlatList
      data={data ?? []}
      keyExtractor={g => String(g.id)}
      contentContainerStyle={s.pad}
      ListHeaderComponent={
        <View style={{ gap: 8 }}>
          <Button title="모집 글 올리기" onPress={() => nav.push('GatheringCreate')} />
          <ErrorText message={error} />
          {loading && <Loading />}
        </View>
      }
      renderItem={({ item: g }) => (
        <Card onPress={() => nav.push('GatheringDetail', { id: g.id })} testID={`gathering-${g.id}`}>
          <Text style={s.h2}>{g.title}</Text>
          <Text style={s.sub}>
            {whenText(g.start_at)} · {label(MEET_MODES, g.meet_mode)}{g.area ? ` · ${g.area}` : ''}
          </Text>
          <Text style={s.sub}>{g.confirmed_count}/{g.capacity}명 · {g.state === 'OPEN' ? '모집 중' : g.state === 'FULL' ? '마감' : g.state}</Text>
        </Card>
      )}
      ListEmptyComponent={loading ? undefined : <Empty text="지금 모집 중인 글이 없어요" />}
    />
  );
}

export function Fact({ name, text }: { name: string; text: string }) {
  return <Text style={s.body}><Text style={finderStyles.factName}>{name}  </Text>{text}</Text>;
}

export function FriendIntroFeed({ showCompose = false }: { showCompose?: boolean } = {}) {
  const nav = useNav();
  const [purpose, setPurpose] = useState<string | undefined>();
  const [err, setErr] = useState<string | null>(null);
  const { data, error, loading } = useLoad(async () => {
    const posts = await friendsApi.intros(purpose);
    const samples = showCompose && posts.length === 0 && (!purpose || purpose === 'DATING')
      ? await friendsApi.demoIntros()
      : [];
    return { posts: samples.length ? samples : posts, preview: samples.length > 0 };
  }, [purpose, showCompose]);
  return (
    <FlatList
      data={(data?.posts ?? []).filter(i => !purpose || i.purpose === purpose)}
      keyExtractor={i => String(i.id)}
      contentContainerStyle={s.pad}
      ListHeaderComponent={
        <View style={{ gap: 12 }}>
          <View style={s.wrap}>
            {showCompose && (
              <Button title="소개글 쓰기" onPress={() => nav.push('FriendHome', { introduce: true })} testID="write-friend-intro" />
            )}
            <Button title="내 소개 관리" kind="ghost" onPress={() => nav.push('IntroManage')} testID="open-intro-manage" />
          </View>
          <View style={s.wrap}>
            {PURPOSES.map(([c, l]) => <Chip key={c} view label={l} selected={purpose === c} onPress={() => setPurpose(purpose === c ? undefined : c)} />)}
          </View>
          {data?.preview && (!purpose || purpose === 'DATING') && <Text style={s.sub}>예시 소개글</Text>}
          <ErrorText message={error ?? err} />
          {loading && <Loading />}
        </View>
      }
      renderItem={({ item: i }) => {
        const rev = i.published;
        return (
          <Card testID={`intro-${i.id}`}>
            {rev?.title ? <Text style={s.h2}>{rev.title}</Text> : null}
            {rev ? <Text style={finderStyles.quote}>“{rev.reason}”</Text> : <Text style={s.h2}>친구 소개</Text>}
            <Text style={s.sub}>
              {[`작성자와 ${label(RELATIONSHIPS, i.relationship)}`, `${label(PURPOSES, i.purpose)} 소개`, i.area].filter(Boolean).join(' · ')}
            </Text>
            {rev ? (
              <View style={finderStyles.facts}>
                <Fact name="성격" text={rev.personality} />
                {rev.hobbies ? <Fact name="취미" text={rev.hobbies} /> : null}
                {rev.good_match ? <Fact name="잘 맞을 사람" text={rev.good_match} /> : null}
                {rev.hashtags?.length ? <Text style={s.sub}>{rev.hashtags.map(h => `#${h}`).join('  ')}</Text> : null}
              </View>
            ) : null}
            {!data?.preview && <View style={s.row}><Button title="연결 요청" kind="love"
              onPress={() => act(() => friendsApi.connect(i.id), setErr, () => Alert.alert('연결을 요청했어요', '소개된 사람이 수락하면 친구가 돼요.'))} /></View>}
          </Card>
        );
      }}
      ListEmptyComponent={loading ? undefined : <Empty text="공개된 소개가 없어요" />}
    />
  );
}

export function FriendHome({ introduce = false, finder = false }: { introduce?: boolean; finder?: boolean } = {}) {
  const nav = useNav();
  const [tab, setTab] = useState<Tab>('search');
  if (introduce) return <FriendsTab introduce />;
  return (
    <View style={s.screen}>
      <View style={finderStyles.header}>
        {finder
          ? <Button title="글 작성" onPress={() => nav.push('FriendListingWrite')} testID="write-listing" />
          : <>
            <Button title="5대5 블라인드" onPress={() => nav.push('Blind')} />
            <Button title="내 프로필" kind="ghost" onPress={() => nav.push('FriendProfileEdit')} testID="open-profile" />
          </>}
      </View>
      <Tabs items={finder ? FINDER_TABS : TABS} value={tab} onChange={setTab} />
      <View style={{ flex: 1 }}>
        {tab === 'search' && <SearchTab titleOnly={finder} />}
        {tab === 'friends' && <FriendsTab />}
        {tab === 'inbox' && <InboxTab />}
        {tab === 'gatherings' && <GatheringsTab />}
        {tab === 'intros' && <FriendIntroFeed />}
      </View>
    </View>
  );
}

const finderStyles = StyleSheet.create({
  header: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, paddingHorizontal: 20, paddingTop: 8, paddingBottom: 10 },
  tools: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  filterToggle: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  filters: { gap: 18, paddingVertical: 16 },
  sortOption: { paddingHorizontal: 6, paddingVertical: 12 },
  sortOn: { color: color.text, fontWeight: '700' },
  listingHeading: { justifyContent: 'space-between', gap: 12, paddingVertical: 10, marginVertical: -10 },
  listingTitle: { flex: 1, gap: 2 },
  reason: { fontSize: 14, lineHeight: 20, color: color.leaf, fontWeight: '600' },
  quote: { fontSize: 19, lineHeight: 28, fontWeight: '700', letterSpacing: -0.4, color: color.text },
  facts: { gap: 2, marginVertical: 6 },
  factName: { color: color.sub },
});
