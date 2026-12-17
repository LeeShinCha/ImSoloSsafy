import { useState } from 'react';

import { api, unwrap } from '../api/client';
import { useNav } from '../nav';
import { useAction } from './hooks';
import { Body, Button, Card, ConfirmButton, ErrorText } from './kit';

/** 짝사랑으로 지정. 상대가 이미 나를 지정했으면 바로 매칭된다. */
export function CrushButton({ userId, name }: { userId: string; name: string }) {
  const nav = useNav();
  const action = useAction();
  const [result, setResult] = useState<'waiting' | 'matched' | null>(null);
  const select = () =>
    action.run(async () => {
      const r = await unwrap(api.POST('/api/v1/crushes', { body: { target_id: userId } }));
      setResult(r.matched ? 'matched' : 'waiting');
    });
  if (result) {
    return (
      <Card>
        <Body>
          {result === 'matched'
            ? `${name}님도 나를 짝사랑으로 골랐어요! 매칭됐어요.`
            : '짝사랑으로 골랐어요. 상대도 나를 고르면 알려 드릴게요.'}
        </Body>
        {result === 'matched' && <Button label="매칭 보러 가기" onPress={() => nav.home('matches')} />}
      </Card>
    );
  }
  return (
    <>
      <ConfirmButton
        label="짝사랑으로 고르기"
        tone="plain"
        question={`${name}님을 짝사랑으로 고를까요? 3명까지 고를 수 있고, 취소한 자리는 7일 뒤에 다시 쓸 수 있어요. 상대에게는 알리지 않아요.`}
        confirmLabel="고르기"
        onConfirm={select}
      />
      <ErrorText>{action.error}</ErrorText>
    </>
  );
}
