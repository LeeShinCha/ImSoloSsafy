import { api, unwrap } from '../api/client';
import { withIeyo } from '../content/characters';
import { LOVE_TYPES } from '../content/loveTypes';
import { useNav } from '../nav';
import { useLoad } from '../ui/hooks';
import { valuesSaved } from './ValueTest';
import { Body, Button, Card, Hint, LinkRow, Loading, Screen, Title } from '../ui/kit';

const load = async () => {
  await Promise.resolve(); // 떠난 화면의 정리(저장 보내기)가 먼저 끝나게 한다
  await valuesSaved();
  const [love, stats, values] = await Promise.all([
    unwrap(api.GET('/api/v1/assessments/love-language/me')),
    unwrap(api.GET('/api/v1/stats/overview')),
    unwrap(api.GET('/api/v1/assessments/values/me')),
  ]);
  return { love, stats, values };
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
  const answered = data.values.answers.length;
  const valueAction =
    answered === 0 ? '답하기' : answered < data.values.total ? '이어서 답하기' : '답 수정하기';
  return (
    <Screen title="테스트">
      <Card>
        <Title>사랑의 언어</Title>
        {receive ? (
          <>
            <Body>
              나는 {receive.primary_types.map(t => LOVE_TYPES[t]?.label ?? t).join(', ')} 유형이에요.
            </Body>
            {receive.character_name && <Body>연애 캐릭터는 {withIeyo(receive.character_name)}.</Body>}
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
        {answered > 0 && (
          <Body>
            {data.values.value_type_label ? `${data.values.value_type_label}이에요. ` : ''}
            {data.values.total}개 중 {answered}개에 답했어요.
          </Body>
        )}
        <Button label={valueAction} onPress={() => nav.push({ name: 'valueTest' })} />
        {answered > 0 && (
          <Button
            label="다른 사람들의 답 보기"
            tone="plain"
            onPress={() => nav.push({ name: 'valueStats' })}
          />
        )}
        {active.VALUE != null && <Hint>지금 {active.VALUE}명이 하고 있어요</Hint>}
      </Card>
      <LinkRow label="연애 캐릭터 도감" value="20종" onPress={() => nav.push({ name: 'loveResult', view: 'book' })} />
      <LinkRow label="오늘의 질문" onPress={() => nav.push({ name: 'daily' })} />
      <LinkRow label="밸런스 게임" onPress={() => nav.push({ name: 'balance' })} />
      <LinkRow label="나의 연애 사용설명서" onPress={() => nav.push({ name: 'manual' })} />
      {data.stats.participants_total != null && (
        <Hint>지금까지 {data.stats.participants_total}명이 참여했어요.</Hint>
      )}
    </Screen>
  );
}
