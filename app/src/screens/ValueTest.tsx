import { useEffect, useMemo, useRef, useState } from 'react';

import { api, unwrap } from '../api/client';
import { useHeartbeat } from '../api/heartbeat';
import { VALUE_CATEGORY_FALLBACK } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad, withKey } from '../ui/hooks';
import { Body, Button, Card, Choice, ErrorText, Hint, Loading, Screen, Title } from '../ui/kit';

type Answers = Record<number, 'ok' | 'no'>;
const ANSWERS = [
  ['ok', '괜찮다'],
  ['no', '안 괜찮다'],
] as const;

const load = async () => {
  await valuesSaved();
  const [questions, mine] = await Promise.all([
    unwrap(api.GET('/api/v1/assessments/values/questions')),
    unwrap(api.GET('/api/v1/assessments/values/me')),
  ]);
  const saved: Answers = {};
  for (const a of mine.answers) {
    saved[a.question_id] = a.is_ok ? 'ok' : 'no';
  }
  return { questions, saved };
};
type Loaded = Awaited<ReturnType<typeof load>>;

const send = (answers: Answers) =>
  unwrap(
    api.POST('/api/v1/assessments/values', {
      body: {
        answers: Object.entries(answers).map(([id, a]) => ({ question_id: Number(id), is_ok: a === 'ok' })),
      },
    }),
  );

/** 나가면서 보낸 저장. 다음 화면이 새 답을 읽도록 이것이 끝나길 기다린다. */
let leaving: Promise<unknown> = Promise.resolve();
export const valuesSaved = () => leaving;

export function ValueTest() {
  const { data, error, reload } = useLoad(load);
  useHeartbeat('VALUE');
  return data ? <ValueForm {...data} /> : <Loading error={error} onRetry={reload} />;
}

function ValueForm({ questions, saved }: Loaded) {
  const nav = useNav();
  const action = useAction();
  const [changed, setChanged] = useState<Answers>({}); // 저장된 답과 달라진 것만
  const [done, setDone] = useState<{ label: string | null; answered: number } | null>(null);
  const unsaved = useRef(changed);
  unsaved.current = done ? {} : changed;
  useEffect(
    () => () => {
      // 중간에 나가도 고른 답은 남긴다 (휴대폰의 뒤로 버튼 포함)
      if (Object.keys(unsaved.current).length > 0) {
        leaving = send(unsaved.current).catch(() => {});
      }
    },
    [],
  );
  const groups = useMemo(() => {
    const byCategory = new Map<string, typeof questions>();
    for (const q of questions) {
      const key = q.category_label ?? VALUE_CATEGORY_FALLBACK;
      byCategory.set(key, [...(byCategory.get(key) ?? []), q]);
    }
    return [...byCategory];
  }, [questions]);

  if (done) {
    return (
      <Screen title="가치관 결과" onBack={nav.back} footer={<Button label="확인" onPress={nav.back} />}>
        <Title>{done.label ? `${done.label}이에요` : '답을 저장했어요'}</Title>
        <Body>
          {questions.length}개 중 {done.answered}개에 답했어요. 같은 문항에 10개 이상 답한 사람끼리 일치율이
          보여요.
        </Body>
        <Button
          label="다른 사람들의 답 보기"
          tone="plain"
          onPress={() => nav.replace({ name: 'valueStats' })}
        />
        <Button
          label="양보할 수 없는 문항 고르기"
          tone="plain"
          onPress={() => nav.replace({ name: 'dealbreakers' })}
        />
      </Screen>
    );
  }
  const count = Object.keys(changed).length;
  const answered = Object.keys({ ...saved, ...changed }).length;
  const submit = () =>
    action.run(async () => {
      const result = await send(changed);
      setDone({ label: result.value_type_label, answered: result.answered });
    });
  return (
    <Screen
      title="가치관"
      onBack={nav.back}
      footer={
        <>
          <Hint>
            {answered} / {questions.length} 답함
          </Hint>
          <ErrorText>{action.error}</ErrorText>
          <Button
            label={count > 0 ? `${count}개 저장하기` : '바뀐 답이 없어요'}
            disabled={count === 0 || action.busy}
            onPress={submit}
          />
        </>
      }
    >
      <Hint>
        연인이 이렇게 한다면 어떨지 골라 주세요. 답하고 싶지 않은 문항은 비워도 돼요. 중간에 나가도 고른 답은
        저장되고, 언제든 바꿀 수 있어요.
      </Hint>
      {groups.map(([category, items]) => (
        <Card key={category}>
          <Title>{category}</Title>
          {items.map(q => (
            <Card key={q.id}>
              <Body>{q.body}</Body>
              <Choice
                options={ANSWERS}
                allowNone={!saved[q.id]}
                value={changed[q.id] ?? saved[q.id] ?? null}
                onChange={v => setChanged(prev => withKey(prev, q.id, v === saved[q.id] ? null : v))}
              />
            </Card>
          ))}
        </Card>
      ))}
    </Screen>
  );
}
