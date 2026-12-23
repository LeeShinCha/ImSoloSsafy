import { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { PublicItem, publicApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, color, ErrorText, Loading, s } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';
import { Chevron, Lead, Note, p, Page, Pill, TextLink } from './parts';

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
    <Page>
      <Lead title="이 사연, 어떻게 생각해요?" text="익명으로 공개된 사연에 투표해 보세요. 투표하면 AI 의견도 볼 수 있어요." />
      <ErrorText message={error} />
      {done && items.length === 0 && !loading ? (
        <Note>
          <Text style={[s.body, p.center]}>아직 공개된 사연이 없어요.</Text>
          <Text style={[p.small, p.center]}>내 사연의 결과 화면에서 공개를 신청할 수 있어요.</Text>
        </Note>
      ) : null}
      {items.map(it => (
        <Pressable key={it.id} accessibilityRole="button" testID={`pub-${it.id}`} onPress={() => nav.push('PublicDetail', { id: it.id })} style={[s.card, f.card]}>
          <Text style={s.body} numberOfLines={4}>{it.summary}</Text>
          <View style={s.row}>
            <View style={[s.wrap, p.fill]}>
              {it.is_mine ? <Pill label="내 사연" /> : null}
              {it.voted ? <Pill label="투표함" tone="main" /> : null}
              {it.closed ? <Pill label="마감" /> : null}
            </View>
            <Text style={f.go}>{it.is_mine || it.voted || it.closed ? '결과 보기' : '투표하기'}</Text>
            <Chevron />
          </View>
        </Pressable>
      ))}
      {loading ? <Loading /> : null}
      {cursor && !loading ? <Button title="더 보기" kind="ghost" testID="pub-more" onPress={() => load(cursor, false)} /> : null}
      <TextLink label="새로고침" testID="pub-reload" onPress={() => load(null, true)} />
    </Page>
  );
}

const f = StyleSheet.create({
  card: { gap: 12 },
  go: { fontSize: 14, fontWeight: '700', color: color.primary, lineHeight: 22 },
});
