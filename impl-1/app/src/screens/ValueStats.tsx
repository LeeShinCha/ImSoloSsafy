import { api, unwrap } from '../api/client';
import { useNav } from '../nav';
import { useLoad } from '../ui/hooks';
import { Bar, Body, Card, Hint, Loading, Screen } from '../ui/kit';

const load = async () => {
  const [questions, stats, mine] = await Promise.all([
    unwrap(api.GET('/api/v1/assessments/values/questions')),
    unwrap(api.GET('/api/v1/stats/values')),
    unwrap(api.GET('/api/v1/assessments/values/me')),
  ]);
  return {
    questions,
    rates: new Map(stats.map(s => [s.question_id, s.ok_rate])),
    mine: new Map(mine.answers.map(a => [a.question_id, a.is_ok])),
  };
};

/** 문항별로 '괜찮다'고 답한 비율. 답한 사람이 적은 문항은 서버가 숫자를 주지 않는다. */
export function ValueStats() {
  const nav = useNav();
  const { data, error, reload } = useLoad(load);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  return (
    <Screen title="다른 사람들의 답" onBack={nav.back}>
      <Hint>한 시간마다 새로 계산해요. 답한 사람이 적은 문항은 비율을 숨겨요.</Hint>
      {data.questions.map(q => {
        const rate = data.rates.get(q.id);
        const my = data.mine.get(q.id);
        return (
          <Card key={q.id}>
            <Body>{q.body}</Body>
            {rate == null ? (
              <Hint>아직 답한 사람이 적어요</Hint>
            ) : (
              <Bar label="괜찮다" percent={Math.round(rate * 100)} strong={my === true} />
            )}
            {my !== undefined && <Hint>내 답: {my ? '괜찮다' : '안 괜찮다'}</Hint>}
          </Card>
        );
      })}
    </Screen>
  );
}
