import { api, unwrap } from '../api/client';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Card, ConfirmButton, ErrorText, Hint, Loading, Screen, Title } from '../ui/kit';

const load = () => unwrap(api.GET('/api/v1/crushes'));

export function Crushes() {
  const nav = useNav();
  const { data, error, reload } = useLoad(load);
  const action = useAction();
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const cancel = (id: number) =>
    action.run(async () => {
      await unwrap(api.DELETE('/api/v1/crushes/{selection_id}', { params: { path: { selection_id: id } } }));
      await reload();
    });
  return (
    <Screen title="짝사랑" onBack={nav.back}>
      <Body>
        {data.slots_total}자리 중 {data.slots_used}자리를 쓰고 있어요.
      </Body>
      <Hint>
        추천 카드나 내가 보낸 관심에서 고를 수 있어요. 서로 짝사랑으로 골랐을 때만 두 사람에게 알리고
        매칭돼요. 한쪽만 골랐을 때는 상대가 알 수 없어요.
      </Hint>
      <ErrorText>{action.error}</ErrorText>
      {data.items.length === 0 && <Body>아직 고른 사람이 없어요.</Body>}
      {data.items.map(c => (
        <Card key={c.id}>
          <Title>{c.name}</Title>
          <ConfirmButton
            label={`${c.name}님 취소`}
            question="취소한 자리는 7일 뒤에 다시 쓸 수 있어요."
            confirmLabel="취소하기"
            onConfirm={() => cancel(c.id)}
          />
        </Card>
      ))}
      {data.cooldown_until.map(at => (
        <Hint key={at}>
          빈자리 하나는 {new Date(at).getMonth() + 1}월 {new Date(at).getDate()}일부터 다시 쓸 수 있어요.
        </Hint>
      ))}
    </Screen>
  );
}
