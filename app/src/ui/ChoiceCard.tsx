import { useState } from 'react';

import type { Schemas } from '../api/client';
import { useAction } from './hooks';
import { Bar, Body, Card, Choice, ErrorText, Hint } from './kit';

/** 질문 하나와 보기. 고르면 바로 저장하고, 답한 사람이 충분하면 비율을 보여 준다. once면 한 번 답한 뒤 바꿀 수 없다. */
export function ChoiceCard<Q extends Schemas['ChoiceQuestionOut']>({
  question,
  submit,
  once = false,
}: {
  question: Q;
  submit: (choice: number) => Promise<Q>;
  once?: boolean;
}) {
  const action = useAction();
  const [q, setQ] = useState(question);
  const counts = q.choice_counts;
  const total = Object.values(counts ?? {}).reduce((sum, n) => sum + n, 0);
  const locked = once && q.my_choice != null;
  return (
    <Card>
      <Body>{q.body}</Body>
      <Choice
        options={q.options.map(o => [String(o.index), o.label] as const)}
        value={q.my_choice == null ? null : String(q.my_choice)}
        onChange={v => !locked && v !== null && action.run(async () => setQ(await submit(Number(v))))}
      />
      {counts &&
        total > 0 &&
        q.options.map(o => (
          <Bar
            key={o.index}
            label={o.label}
            percent={Math.round(((counts[o.index] ?? 0) / total) * 100)}
            strong={o.index === q.my_choice}
          />
        ))}
      {q.my_choice != null && !counts && <Hint>골랐어요. 답한 사람이 더 모이면 비율이 보여요.</Hint>}
      {locked && <Hint>오늘의 질문은 한 번만 답할 수 있어요.</Hint>}
      <ErrorText>{action.error}</ErrorText>
    </Card>
  );
}
