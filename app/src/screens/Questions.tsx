import { api, ApiError, unwrap } from '../api/client';
import { useHeartbeat } from '../api/heartbeat';
import { useNav } from '../nav';
import { ChoiceCard } from '../ui/ChoiceCard';
import { useLoad } from '../ui/hooks';
import { Body, Hint, Loading, Screen } from '../ui/kit';

const loadBalance = () => unwrap(api.GET('/api/v1/balance-games'));
const loadDaily = async () => {
  try {
    return { question: await unwrap(api.GET('/api/v1/daily-question')) };
  } catch (e) {
    if (e instanceof ApiError && e.code === 'QUESTION_NOT_FOUND') {
      return { question: null };
    }
    throw e;
  }
};

/** 오늘의 질문 (매일 자정에 바뀜). */
export function Daily() {
  const nav = useNav();
  const { data, error, reload } = useLoad(loadDaily);
  useHeartbeat('DAILY');
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const q = data.question;
  return (
    <Screen title="오늘의 질문" onBack={nav.back}>
      {q ? (
        <ChoiceCard
          question={q}
          once
          submit={choice =>
            unwrap(
              api.POST('/api/v1/daily-question/answer', {
                body: { question_id: q.id, choice },
              }),
            )
          }
        />
      ) : (
        <Body>오늘의 질문이 아직 없어요.</Body>
      )}
      <Hint>질문은 매일 바뀌고, 하루에 한 번만 답할 수 있어요. 내 답은 다른 사람에게 보이지 않아요.</Hint>
    </Screen>
  );
}

export function Balance() {
  const nav = useNav();
  const { data, error, reload } = useLoad(loadBalance);
  useHeartbeat('BALANCE');
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  return (
    <Screen title="밸런스 게임" onBack={nav.back}>
      <Hint>둘 중 하나만 골라요. 다시 골라도 돼요. 내 답은 다른 사람에게 보이지 않아요.</Hint>
      {data.length === 0 && <Body>아직 문항이 없어요.</Body>}
      {data.map(q => (
        <ChoiceCard
          key={q.id}
          question={q}
          submit={choice =>
            unwrap(
              api.POST('/api/v1/balance-games/answer', {
                body: { question_id: q.id, choice },
              }),
            )
          }
        />
      ))}
    </Screen>
  );
}
