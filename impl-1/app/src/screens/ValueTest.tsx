import { useMemo, useState } from 'react';

import { api, unwrap } from '../api/client';
import { useHeartbeat } from '../api/heartbeat';
import { VALUE_CATEGORY_FALLBACK } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad, withKey } from '../ui/hooks';
import { Body, Button, Card, Choice, ErrorText, Hint, Loading, Screen, Title } from '../ui/kit';

const load = () => unwrap(api.GET('/api/v1/assessments/values/questions'));
const ANSWERS = [
  ['ok', '괜찮다'],
  ['no', '안 괜찮다'],
] as const;

export function ValueTest() {
  const nav = useNav();
  const { data, error, reload } = useLoad(load);
  const action = useAction();
  const [answers, setAnswers] = useState<Record<number, 'ok' | 'no'>>({});
  const [done, setDone] = useState<{ label: string | null; answered: number } | null>(null);
  useHeartbeat('VALUE');
  const groups = useMemo(() => {
    const byCategory = new Map<string, NonNullable<typeof data>>();
    for (const q of data ?? []) {
      const key = q.category ?? VALUE_CATEGORY_FALLBACK;
      byCategory.set(key, [...(byCategory.get(key) ?? []), q]);
    }
    return [...byCategory];
  }, [data]);

  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  if (done) {
    return (
      <Screen title="가치관 결과" onBack={nav.back} footer={<Button label="확인" onPress={nav.back} />}>
        <Title>{done.label ? `${done.label}이에요` : '답을 저장했어요'}</Title>
        <Body>
          지금까지 {done.answered}개에 답했어요. 같은 문항에 10개 이상 답한 사람끼리 일치율이 보여요.
        </Body>
        <Button
          label="양보할 수 없는 문항 고르기"
          tone="plain"
          onPress={() => nav.replace({ name: 'dealbreakers' })}
        />
      </Screen>
    );
  }
  const count = Object.keys(answers).length;
  const submit = () =>
    action.run(async () => {
      const result = await unwrap(
        api.POST('/api/v1/assessments/values', {
          body: {
            answers: Object.entries(answers).map(([id, a]) => ({
              question_id: Number(id),
              is_ok: a === 'ok',
            })),
          },
        }),
      );
      setDone({ label: result.value_type_label, answered: result.answered });
    });
  return (
    <Screen
      title="가치관"
      onBack={nav.back}
      footer={
        <>
          <ErrorText>{action.error}</ErrorText>
          <Button label={`${count}개 저장하기`} disabled={count === 0 || action.busy} onPress={submit} />
        </>
      }
    >
      <Hint>
        연인이 이렇게 한다면 어떨지 골라 주세요. 답하고 싶지 않은 문항은 비워도 돼요. 다시 답하면 새 답으로
        바뀌어요.
      </Hint>
      {groups.map(([category, questions]) => (
        <Card key={category}>
          <Hint>{category}</Hint>
          {questions.map(q => (
            <Card key={q.id}>
              <Body>{q.body}</Body>
              <Choice
                options={ANSWERS}
                allowNone
                value={answers[q.id] ?? null}
                onChange={v => setAnswers(prev => withKey(prev, q.id, v))}
              />
            </Card>
          ))}
        </Card>
      ))}
    </Screen>
  );
}
