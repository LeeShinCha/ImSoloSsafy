import { useCallback, useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { PublicItem, publicApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, Empty, ErrorText, Loading, s } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';

export function PublicFeed() {
  const nav = useNav();
  const [items, setItems] = useState<PublicItem[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (from: string | null, reset: boolean) => {
    setLoading(true);
    try {
      const page = await publicApi.list(from);
      setItems(prev => (reset ? page.items : [...prev, ...page.items]));
      setCursor(page.next_cursor);
      setDone(true);
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(null, true); }, [load]);

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>이 사연, 어떻게 생각해요?</Text>
      <Text style={s.sub}>익명으로 공개된 사연에 투표해 보세요. 투표하면 AI 의견도 볼 수 있어요.</Text>
      <ErrorText message={error} />
      {done && items.length === 0 && !loading ? <Empty text="아직 공개된 사연이 없어요." /> : null}
      {items.map(it => (
        <Card key={it.id} testID={`pub-${it.id}`} onPress={() => nav.push('PublicDetail', { id: it.id })}>
          <Text style={s.body} numberOfLines={4}>{it.summary}</Text>
          <View style={s.row}>
            {it.is_mine ? <Text style={s.sub}>내 사연</Text> : null}
            {it.voted ? <Text style={s.sub}>투표함</Text> : null}
            {it.closed ? <Text style={s.sub}>마감</Text> : null}
          </View>
        </Card>
      ))}
      {loading ? <Loading /> : null}
      {cursor && !loading ? <Button title="더 보기" kind="ghost" testID="pub-more" onPress={() => load(cursor, false)} /> : null}
      <Button title="새로고침" kind="ghost" testID="pub-reload" onPress={() => load(null, true)} />
    </ScrollView>
  );
}
