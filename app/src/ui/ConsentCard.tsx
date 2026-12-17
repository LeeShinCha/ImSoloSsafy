import { api, unwrap, type Schemas } from '../api/client';
import { useAction } from './hooks';
import { Body, Button, Card, ErrorText } from './kit';

export type ConsentKind = Schemas['ConsentIn']['kind'];

export const loadConsents = async () => {
  const list = await unwrap(api.GET('/api/v1/me/consents'));
  return new Set(list.filter(c => c.agreed && !c.needs_renewal).map(c => c.kind));
};

/** 기능을 쓰기 직전에 받는 선택 동의. 미리 켜 두지 않는다. */
export function ConsentCard({
  kind,
  text,
  onAgreed,
}: {
  kind: ConsentKind;
  text: string;
  onAgreed: () => void;
}) {
  const { busy, error, run } = useAction();
  return (
    <Card>
      <Body>{text}</Body>
      <ErrorText>{error}</ErrorText>
      <Button
        label="동의하고 계속"
        disabled={busy}
        onPress={() =>
          run(async () => {
            await unwrap(api.POST('/api/v1/me/consents', { body: { kind } }));
            onAgreed();
          })
        }
      />
    </Card>
  );
}
