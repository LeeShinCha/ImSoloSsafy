import { useState } from 'react';

import { api, unwrap } from '../api/client';
import { PRIORITY_FACTORS } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, ErrorText, Hint, Loading, Row, Screen, Title } from '../ui/kit';

const load = () => unwrap(api.GET('/api/v1/me/priorities'));

export function Priorities() {
  const { data, error, reload } = useLoad(load);
  return data ? <Form saved={data.factors} /> : <Loading error={error} onRetry={reload} />;
}

function Form({ saved }: { saved: string[] }) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const [order, setOrder] = useState(saved.length ? saved : PRIORITY_FACTORS.map(([code]) => code as string));
  const up = (i: number) =>
    setOrder(prev => [...prev.slice(0, i - 1), prev[i], prev[i - 1], ...prev.slice(i + 1)]);
  const save = (factors: string[]) =>
    run(async () => {
      await unwrap(api.PUT('/api/v1/me/priorities', { body: { factors } }));
      nav.back();
    });
  return (
    <Screen
      title="이상형 TOP 5"
      onBack={nav.back}
      footer={
        <>
          <ErrorText>{error}</ErrorText>
          <Button label="이 순서로 저장" disabled={busy} onPress={() => save(order)} />
          {saved.length > 0 && (
            <Button label="순위 없애기" tone="plain" disabled={busy} onPress={() => save([])} />
          )}
        </>
      }
    >
      <Body>중요하게 보는 순서대로 놓아 주세요. 위에 있을수록 추천에 더 크게 반영돼요.</Body>
      <Hint>나만 볼 수 있어요. 바꾼 순서는 조금 뒤 추천에 반영돼요.</Hint>
      {order.map((code, i) => {
        const [, label, hint] = PRIORITY_FACTORS.find(([c]) => c === code) ?? [code, code, ''];
        return (
          <Card key={code}>
            <Title>
              {i + 1}위 {label}
            </Title>
            <Hint>{hint}</Hint>
            {i > 0 && (
              <Row>
                <Button label={`${label} 위로`} tone="plain" onPress={() => up(i)} />
              </Row>
            )}
          </Card>
        );
      })}
    </Screen>
  );
}
