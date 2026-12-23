import { useState } from 'react';
import { StyleSheet, Text } from 'react-native';

import { api, ApiError, unwrap, type Schemas } from '../api/client';
import { DISCLAIMER } from '../content/loveTypes';
import { useNav, type Route } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, ErrorText, Hint, LinkRow, List, Loading, Row, Screen, Title } from '../ui/kit';
import { Person } from '../ui/Person';
import { ReportBlock } from '../ui/ReportBlock';
import { color } from '../ui/theme';

type Feed = Schemas['FeedOut'];
const fetchFeed = (cursor?: string) =>
  unwrap(
    api.GET('/api/v1/recommendations', {
      params: { query: cursor ? { cursor } : {} },
    }),
  );
const load = () => fetchFeed();

const EMPTY: Record<string, { title: string; text: string; action?: [string, Route] }> = {
  NOT_JOINED: {
    title: '매칭에 참여해 보세요',
    text: '준비할 것을 하나씩 알려 드릴게요.',
    action: ['참여 준비하기', { name: 'join' }],
  },
  PAUSED: {
    title: '잠시 쉬는 중이에요',
    text: '다시 시작하면 추천을 받을 수 있어요.',
    action: ['설정 열기', { name: 'preferences', tab: 'who' }],
  },
  NOT_READY: {
    title: '확인할 것이 남아 있어요',
    text: '필요한 항목을 채우면 다시 추천을 받을 수 있어요.',
    action: ['남은 항목 보기', { name: 'join' }],
  },
  PREPARING: {
    title: '추천을 준비하고 있어요',
    text: '10분쯤 뒤에 다시 확인해 주세요.',
  },
  NO_CANDIDATES: {
    title: '조건에 맞는 사람이 아직 없어요',
    text: '이상형의 ‘제외’나 나이·캠퍼스 조건을 줄이면 더 많은 사람을 만날 수 있어요.',
    action: ['조건 보기', { name: 'preferences', tab: 'who' }],
  },
  ALL_SEEN: {
    title: '오늘 추천을 모두 봤어요',
    text: '새로운 사람이 참여하면 여기에 보여 드릴게요.',
  },
};

export function FeedScreen() {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad<Feed>(load);
  const action = useAction();
  const [matched, setMatched] = useState<{ id: number; name: string } | null>(null);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  if (matched) {
    return (
      <Screen title="매칭됐어요">
        <Title>{matched.name}님도 관심을 보냈어요!</Title>
        <Body>연락 수단을 공유하면 앱 밖에서 이야기할 수 있어요.</Body>
        <Button
          label="매칭 보기"
          onPress={() => {
            setMatched(null);
            nav.push({ name: 'match', matchId: matched.id });
          }}
        />
        <Button label="계속 둘러보기" tone="plain" onPress={() => setMatched(null)} />
      </Screen>
    );
  }
  const card = data.items[0];
  // 오늘의 질문·밸런스 게임은 추천 탭에 둔다 (2026-12-21, 테스트 탭에서 옮김). 사람이 먼저 보이도록 카드 아래에 놓는다
  const extras = (
    <List>
      <LinkRow label="오늘의 질문" onPress={() => nav.push({ name: 'daily' })} />
      <LinkRow label="밸런스 게임" onPress={() => nav.push({ name: 'balance' })} />
    </List>
  );
  if (!card) {
    const empty = EMPTY[data.empty_reason ?? 'ALL_SEEN'] ?? EMPTY.ALL_SEEN;
    return (
      <Screen title="추천">
        <Card>
          <Title>{empty.title}</Title>
          <Body>{empty.text}</Body>
          {empty.action ? (
            <Button label={empty.action[0]} onPress={() => nav.push((empty.action as [string, Route])[1])} />
          ) : (
            <Button label="새로고침" tone="plain" onPress={reload} />
          )}
        </Card>
        {extras}
      </Screen>
    );
  }

  /** 본 카드를 치우고, 다 봤으면 다음 쪽을 불러온다. */
  const advance = async () => {
    const rest = data.items.slice(1);
    if (rest.length > 0) {
      setData({ ...data, items: rest });
    } else if (data.next_cursor) {
      setData(await fetchFeed(data.next_cursor));
    } else {
      setData({ ...data, items: [], empty_reason: 'ALL_SEEN' });
    }
  };
  const react = (kind: 'LIKE' | 'PASS') =>
    action.run(async () => {
      try {
        const result = await unwrap(
          api.POST('/api/v1/reactions', {
            body: { target_id: card.user_id, kind },
          }),
        );
        if (result.matched && result.match_id != null) {
          setMatched({ id: result.match_id, name: card.name });
        }
      } catch (e) {
        // 그사이 상대가 떠났거나 이미 반응한 카드면 그냥 다음 사람으로
        if (!(e instanceof ApiError && ['ALREADY_REACTED', 'USER_NOT_FOUND'].includes(e.code))) {
          throw e;
        }
      }
      await advance();
    });

  return (
    <Screen
      title="추천"
      footer={
        <>
          <ErrorText>{action.error}</ErrorText>
          <Row>
            <Button grow label="넘기기" tone="plain" disabled={action.busy} onPress={() => react('PASS')} />
            <Button
              grow
              label="관심 보내기"
              tone="like"
              disabled={action.busy}
              onPress={() => react('LIKE')}
            />
          </Row>
        </>
      }
    >
      <Person key={card.user_id} person={card} />
      {(card.reasons.length > 0 || card.value_match_rate != null) && (
        <Card>
          <Title>이런 점이 잘 맞아요</Title>
          {card.reasons.map(r => (
            <Text key={r} style={styles.fit}>{r}</Text>
          ))}
          {card.value_match_rate != null && <Text style={styles.fit}>가치관 일치율 {card.value_match_rate}%</Text>}
          <Hint>{DISCLAIMER}</Hint>
        </Card>
      )}
      {extras}
      <Hint>관심은 상대에게 알리지 않아요. 서로 관심을 보내면 매칭돼요. 넘긴 사람은 다시 나오지 않아요.</Hint>
      <ReportBlock key={`r-${card.user_id}`} userId={card.user_id} onBlocked={() => action.run(advance)} />
    </Screen>
  );
}

const styles = StyleSheet.create({
  fit: { fontSize: 16, lineHeight: 24, fontWeight: '600', color: color.leaf },
});
