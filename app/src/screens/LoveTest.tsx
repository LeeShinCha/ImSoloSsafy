import { useState } from 'react';

import { api, unwrap } from '../api/client';
import { useHeartbeat } from '../api/heartbeat';
import { useNav, type Perspective } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Button, Chip, ErrorText, Hint, Loading, Screen, Title } from '../ui/kit';

const load = () => unwrap(api.GET('/api/v1/assessments/love-language/questions'));

export function LoveTest({ perspective }: { perspective: Perspective }) {
  const nav = useNav();
  const { data, error, reload } = useLoad(load);
  const action = useAction();
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  useHeartbeat('LOVE_LANGUAGE');

  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const question = data[index];
  if (!question) {
    return (
      <Screen title="사랑의 언어" onBack={nav.back}>
        <Title>문항을 준비하고 있어요.</Title>
      </Screen>
    );
  }
  const last = index === data.length - 1;
  const submit = () =>
    action.run(async () => {
      await unwrap(
        api.POST('/api/v1/assessments/love-language', {
          body: {
            perspective,
            answers: data.map(q => ({ question_id: q.id, choice: answers[q.id] })),
          },
        }),
      );
      nav.replace({ name: 'loveResult' });
    });

  return (
    <Screen
      title={perspective === 'RECEIVE' ? '받고 싶은 방식' : '표현하는 방식'}
      onBack={() => (index > 0 ? setIndex(index - 1) : nav.back())}
      footer={
        <Button
          label={last ? '결과 보기' : '다음'}
          disabled={answers[question.id] === undefined || action.busy}
          onPress={last ? submit : () => setIndex(index + 1)}
        />
      }
    >
      <Hint>
        {index + 1} / {data.length}
      </Hint>
      {/* 문항 문구는 "받고 싶은 것"을 묻는다. 표현하는 방식에서는 같은 보기를 주는 입장으로 묻는다 */}
      <Title>{perspective === 'GIVE' ? '어떻게 마음을 표현할까요?' : question.body}</Title>
      {perspective === 'GIVE' && <Hint>내가 상대에게 해 주고 싶은 쪽을 골라 주세요.</Hint>}
      {(question.options ?? []).map(o => (
        <Chip
          big
          key={o.index}
          role="radio"
          label={o.label}
          selected={answers[question.id] === o.index}
          onPress={() => setAnswers({ ...answers, [question.id]: o.index })}
        />
      ))}
      <ErrorText>{action.error}</ErrorText>
    </Screen>
  );
}
