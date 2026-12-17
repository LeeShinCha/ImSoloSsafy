import { useCallback } from 'react';

import { api, unwrap } from '../api/client';
import { DISCLAIMER, LOVE_TYPES } from '../content/loveTypes';
import { useNav } from '../nav';
import { useLoad } from '../ui/hooks';
import { Body, Card, Hint, Loading, Screen, Title } from '../ui/kit';

/** 매칭된 두 사람의 궁합 리포트. 서로 다르게 답한 문항은 보여 주지 않는다. */
export function Report({ matchId }: { matchId: number }) {
  const nav = useNav();
  const load = useCallback(
    () => unwrap(api.GET('/api/v1/matches/{match_id}/report', { params: { path: { match_id: matchId } } })),
    [matchId],
  );
  const { data, error, reload } = useLoad(load);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const mine = LOVE_TYPES[data.my_love_type ?? ''];
  const partner = LOVE_TYPES[data.partner_love_type ?? ''];
  const same = data.my_love_type === data.partner_love_type;
  const fits = same || mine?.good.includes(data.partner_love_type ?? '');
  return (
    <Screen title="궁합 리포트" onBack={nav.back}>
      <Card>
        <Title>두 사람의 공통점</Title>
        {data.value_match_rate != null && <Body>가치관 일치율 {data.value_match_rate}%</Body>}
        {data.reasons.map(r => (
          <Body key={r}>{r}</Body>
        ))}
        {data.value_match_rate == null && data.reasons.length === 0 && (
          <Body>아직 비교할 답이 적어요. 만나서 서로 물어보세요.</Body>
        )}
      </Card>
      {mine && partner && (
        <Card>
          <Title>사랑의 언어</Title>
          <Body>
            나는 {mine.label}, 상대는 {partner.label} 유형이에요.
          </Body>
          <Body>
            {same
              ? '같은 방식으로 마음을 느껴서 표현이 잘 전해져요.'
              : fits
              ? '표현 방식이 잘 어울리는 편이에요.'
              : '마음을 느끼는 방식이 달라요. 서로의 방식을 알아 두면 좋아요.'}
          </Body>
          <Body>상대에게는: {partner.tip}</Body>
        </Card>
      )}
      <Card>
        <Title>자세한 설명</Title>
        <Body>{data.body ?? '아직 준비 중이에요. 준비되면 여기에 보여 드릴게요.'}</Body>
      </Card>
      <Hint>{DISCLAIMER}</Hint>
    </Screen>
  );
}
