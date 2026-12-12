import { api, unwrap } from '../api/client';
import { LOVE_TYPES } from '../content/loveTypes';
import { useNav } from '../nav';
import { useLoad } from '../ui/hooks';
import { Body, Button, Card, Hint, Loading, Screen, Title } from '../ui/kit';

const load = async () => {
  const [love, stats] = await Promise.all([
    unwrap(api.GET('/api/v1/assessments/love-language/me')),
    unwrap(api.GET('/api/v1/stats/overview')),
  ]);
  return { love, stats };
};

export function Tests() {
  const nav = useNav();
  const { data, error, reload } = useLoad(load);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const receive = data.love.find(r => r.perspective === 'RECEIVE');
  const give = data.love.find(r => r.perspective === 'GIVE');
  const active = data.stats.active_now;
  return (
    <Screen title="테스트">
      <Card>
        <Title>사랑의 언어</Title>
        {receive ? (
          <>
            <Body>
              나는 {receive.primary_types.map(t => LOVE_TYPES[t]?.label ?? t).join(', ')} 유형이에요.
            </Body>
            <Button label="결과 보기" onPress={() => nav.push({ name: 'loveResult' })} />
            <Button
              label="다시 하기"
              tone="plain"
              onPress={() => nav.push({ name: 'loveTest', perspective: 'RECEIVE' })}
            />
            <Button
              label={give ? '표현하는 방식 다시 하기' : '표현하는 방식도 알아보기'}
              tone="plain"
              onPress={() => nav.push({ name: 'loveTest', perspective: 'GIVE' })}
            />
          </>
        ) : (
          <>
            <Body>어떤 방식으로 사랑받고 싶은지 알아봐요. 매칭에 참여하려면 꼭 필요해요.</Body>
            <Button label="시작하기" onPress={() => nav.push({ name: 'loveTest', perspective: 'RECEIVE' })} />
          </>
        )}
        {active.LOVE_LANGUAGE != null && <Hint>지금 {active.LOVE_LANGUAGE}명이 하고 있어요</Hint>}
      </Card>
      <Card>
        <Title>가치관</Title>
        <Body>괜찮은지 아닌지만 골라요. 내 답은 다른 사람에게 보이지 않고, 일치율 계산에만 써요.</Body>
        <Button label="답하기" onPress={() => nav.push({ name: 'valueTest' })} />
        {active.VALUE != null && <Hint>지금 {active.VALUE}명이 하고 있어요</Hint>}
      </Card>
      {data.stats.participants_total != null && (
        <Hint>지금까지 {data.stats.participants_total}명이 참여했어요.</Hint>
      )}
    </Screen>
  );
}
