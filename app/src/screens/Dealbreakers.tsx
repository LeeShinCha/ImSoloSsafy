import { useState } from 'react';

import { api, unwrap } from '../api/client';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Check, ErrorText, Hint, Loading, Screen } from '../ui/kit';

const load = async () => {
  const [questions, mine, answers] = await Promise.all([
    unwrap(api.GET('/api/v1/assessments/values/questions')),
    unwrap(api.GET('/api/v1/me/dealbreakers')),
    unwrap(api.GET('/api/v1/assessments/values/me')),
  ]);
  const answered = new Map(answers.answers.map(a => [a.question_id, a.is_ok]));
  return {
    questions: questions.filter(q => answered.has(q.id)),
    mine,
    answered,
  };
};
type Loaded = Awaited<ReturnType<typeof load>>;

export function Dealbreakers() {
  const { data, error, reload } = useLoad(load);
  return data ? <DealbreakersForm {...data} /> : <Loading error={error} onRetry={reload} />;
}

function DealbreakersForm({ questions, mine, answered }: Loaded) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const active = new Set(questions.map(q => q.id));
  const [ids, setIds] = useState(mine.question_ids.filter(id => active.has(id)));
  const max = mine.max_count ?? 5;
  const save = () =>
    run(async () => {
      await unwrap(api.PUT('/api/v1/me/dealbreakers', { body: { question_ids: ids } }));
      nav.back();
    });
  return (
    <Screen
      title="양보할 수 없는 가치관"
      onBack={nav.back}
      footer={
        <>
          <ErrorText>{error}</ErrorText>
          <Button label={`저장 (${ids.length}/${max})`} disabled={busy || ids.length > max} onPress={save} />
        </>
      }
    >
      <Body>여기서 고른 문항 중, 나와 다른 답을 가지고 있는 사람과는 서로 추천되지 않아요.</Body>
      <Hint>내가 답한 문항만 {max}개까지 고를 수 있어요. 다른 사람에게는 보이지 않아요.</Hint>
      {questions.length === 0 && (
        <>
          <Body>먼저 가치관 테스트에 답해 주세요.</Body>
          <Button label="가치관 테스트 하기" onPress={() => nav.replace({ name: 'valueTest' })} />
        </>
      )}
      {questions.map(q => (
        <Check
          key={q.id}
          label={`${q.body} (내 답: ${answered.get(q.id) ? '괜찮다' : '안 괜찮다'})`}
          value={ids.includes(q.id)}
          onChange={on => setIds(on ? [...ids, q.id] : ids.filter(id => id !== q.id))}
        />
      ))}
    </Screen>
  );
}
