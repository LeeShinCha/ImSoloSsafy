import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { call, type S } from '../../api/http';
import { Card, color, ErrorText, s } from '../../community/ui/kit';
import { errMsg, useLoad } from '../../community/ui/useLoad';

export function Poll({ poll, submit, title }: {
  poll: S['PollOut'];
  submit: (idx: number) => Promise<void>;
  title?: string;
}) {
  const [pick, setPick] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const canVote = poll.my_vote == null && !poll.closed;
  async function choose(idx: number) {
    if (!canVote || busy) return;
    setError(null);
    if (pick !== idx) {
      setPick(idx);
      return;
    }
    setBusy(true);
    try {
      await submit(idx);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card testID="poll">
      {title && <Text style={s.h2}>{title}</Text>}
      <Text style={s.sub}>{poll.closed ? '투표 마감' : new Date(poll.closes_at).toLocaleString('ko-KR',
        { month: 'long', day: 'numeric', weekday: 'short', hour: 'numeric', minute: '2-digit' }) + ' 마감'}</Text>
      <View style={styles.options}>
        {poll.options.map(o => {
          const mine = (poll.my_vote ?? pick) === o.idx;
          return (
            <Pressable key={o.idx} accessibilityRole="button" aria-pressed={mine} disabled={!canVote || busy}
              testID={'vote-' + o.idx} onPress={() => choose(o.idx)} style={[styles.option, mine && styles.mine]}>
              <Text style={styles.label}>{o.label}</Text>
              {o.votes == null ? null : (
                <Text style={styles.votes}>
                  <Text style={styles.percent}>{poll.total ? Math.round(o.votes / poll.total * 100) : 0}%</Text>  {o.votes}표
                </Text>
              )}
            </Pressable>
          );
        })}
      </View>
      {canVote && <Text style={s.body}>{pick == null ? '투표하면 결과를 볼 수 있어요' :
        '확정 후에는 변경할 수 없어요. 같은 보기를 한 번 더 누르면 투표가 확정돼요.'}</Text>}
      <ErrorText message={error} />
    </Card>
  );
}

// 답을 나란히 놓고, 내가 고른 답만 분홍이다 (웹의 밸런스 게임과 같은 모양)
const styles = StyleSheet.create({
  options: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: 6 },
  option: { opacity: 1, flexGrow: 1, flexBasis: '40%', minHeight: 124, justifyContent: 'space-between', gap: 14, padding: 18, borderRadius: 22, backgroundColor: color.chip },
  mine: { backgroundColor: color.petal },
  label: { fontSize: 18, lineHeight: 26, fontWeight: '700', letterSpacing: -0.4, color: color.text },
  votes: { fontSize: 14, color: color.text },
  percent: { fontSize: 30, fontWeight: '800', letterSpacing: -1.2 },
});

const endpoint = '/board/daily-balance';

export function DailyBalance() {
  const { data, setData, reload, error } = useLoad(() => call<S['DailyPollOut']>('GET', endpoint), []);
  useEffect(() => {
    if (!data) return;
    const delay = Math.max(1000, Date.parse(data.closes_at) - Date.now() + 500);
    const timer = setTimeout(reload, delay);
    return () => clearTimeout(timer);
  }, [data, reload]);
  if (!data) return <ErrorText message={error} />;
  return <Poll key={data.day} title="오늘의 밸런스 게임" poll={data} submit={async option => {
    try {
      setData(await call<S['DailyPollOut']>('POST', endpoint, { option, day: data.day }));
    } catch (e) {
      reload();
      throw e;
    }
  }} />;
}
