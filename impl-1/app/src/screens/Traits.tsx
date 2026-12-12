import { useState } from 'react';

import { api, unwrap } from '../api/client';
import { useNav } from '../nav';
import { ConsentCard, loadConsents, type ConsentKind } from '../ui/ConsentCard';
import { useAction, useLoad, withKey } from '../ui/hooks';
import { Button, Choice, ErrorText, Group, Hint, Loading, Screen } from '../ui/kit';

const load = async () => {
  const [factors, mine, consents] = await Promise.all([
    unwrap(api.GET('/api/v1/traits')),
    unwrap(api.GET('/api/v1/me/traits')),
    loadConsents(),
  ]);
  return { factors, mine: mine.traits, consents };
};
type Loaded = Awaited<ReturnType<typeof load>>;

export function Traits() {
  const { data, error, reload } = useLoad(load);
  return data ? <TraitsForm {...data} /> : <Loading error={error} onRetry={reload} />;
}

function TraitsForm({ factors, mine, consents }: Loaded) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const [traits, setTraits] = useState<Record<string, string>>(mine);
  const [agreed, setAgreed] = useState<Set<string>>(consents);
  const save = () =>
    run(async () => {
      await unwrap(api.PUT('/api/v1/me/traits', { body: { traits } }));
      nav.back();
    });
  return (
    <Screen
      title="내 특성"
      onBack={nav.back}
      footer={
        <>
          <ErrorText>{error}</ErrorText>
          <Button label="저장" disabled={busy} onPress={save} />
        </>
      }
    >
      <Hint>서로의 이상형에 맞는지 계산할 때 써요. 비워 둔 항목은 계산에서 빠져요.</Hint>
      {factors.map(f => (
        <Group
          key={f.code}
          label={f.is_required ? `${f.label} (필수)` : f.label}
          hint={f.is_public ? '추천 카드에 보여요' : '다른 사람에게 보이지 않아요'}
        >
          {f.needs_consent && !agreed.has(f.needs_consent) ? (
            <ConsentCard
              kind={f.needs_consent as ConsentKind}
              text={`${f.label} 정보는 따로 동의를 받아요. 동의를 거두면 바로 지워져요.`}
              onAgreed={() => setAgreed(new Set([...agreed, f.needs_consent as string]))}
            />
          ) : (
            <Choice
              options={f.options.map(o => [o.code, o.label] as const)}
              allowNone={!f.is_required}
              value={traits[f.code] ?? null}
              onChange={v => setTraits(prev => withKey(prev, f.code, v))}
            />
          )}
        </Group>
      ))}
    </Screen>
  );
}
