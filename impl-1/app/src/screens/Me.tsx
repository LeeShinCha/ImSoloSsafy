import { api, unwrap } from '../api/client';
import { tokens } from '../api/tokens';
import { CONSENTS } from '../labels';
import { useNav } from '../nav';
import type { ConsentKind } from '../ui/ConsentCard';
import { useAction, useLoad } from '../ui/hooks';
import {
  Body,
  Button,
  Card,
  ConfirmButton,
  ErrorText,
  Hint,
  LinkRow,
  Loading,
  Screen,
  Title,
} from '../ui/kit';

const load = async () => {
  const [consents, sanctions, settings] = await Promise.all([
    unwrap(api.GET('/api/v1/me/consents')),
    unwrap(api.GET('/api/v1/me/sanctions')),
    unwrap(api.GET('/api/v1/me/match-settings')),
  ]);
  return { consents, sanctions: sanctions.filter(s => s.active), settings };
};

export function Me({ onSignedOut }: { onSignedOut: () => void }) {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad(load);
  const action = useAction();
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const withdrawConsent = (kind: string) =>
    action.run(async () => {
      const consents = await unwrap(
        api.DELETE('/api/v1/me/consents/{kind}', { params: { path: { kind: kind as ConsentKind } } }),
      );
      setData({ ...data, consents });
    });
  const logout = () =>
    action.run(async () => {
      const pair = await tokens.get();
      if (pair) {
        await unwrap(api.POST('/api/v1/auth/logout', { body: { refresh: pair.refresh } })).catch(() => {}); // 서버가 안 돼도 이 기기에서는 로그아웃
      }
      await tokens.clear();
      onSignedOut();
    });
  const leaveService = () =>
    action.run(async () => {
      await unwrap(api.DELETE('/api/v1/me'));
      await tokens.clear();
      onSignedOut();
    });
  const status =
    data.settings.mode !== 'MATCHING' ? '참여 안 함' : data.settings.paused ? '쉬는 중' : '참여 중';

  return (
    <Screen title="내 정보">
      {data.sanctions.map(s => (
        <Card key={s.id}>
          <Title>이용 제한 중</Title>
          <Body>{s.reason}</Body>
          <Hint>
            {s.ends_at
              ? `${new Date(s.ends_at).toLocaleDateString('ko-KR')}까지`
              : '기간이 정해지지 않았어요'}
          </Hint>
        </Card>
      ))}
      {data.settings.mode !== 'MATCHING' && (
        <Button label="매칭 참여하기" onPress={() => nav.push({ name: 'join' })} />
      )}
      <LinkRow label="프로필" onPress={() => nav.push({ name: 'profile' })} />
      <LinkRow label="사진" onPress={() => nav.push({ name: 'photos' })} />
      <LinkRow label="내 특성" onPress={() => nav.push({ name: 'traits' })} />
      <LinkRow label="만나고 싶은 사람" value={status} onPress={() => nav.push({ name: 'matchSettings' })} />
      <LinkRow label="이상형" onPress={() => nav.push({ name: 'preferences' })} />
      <LinkRow label="이상형 TOP 5" onPress={() => nav.push({ name: 'priorities' })} />
      <LinkRow label="양보할 수 없는 가치관" onPress={() => nav.push({ name: 'dealbreakers' })} />
      {data.consents
        .filter(c => c.agreed && !c.required)
        .map(c => (
          <ConfirmButton
            key={c.kind}
            label={`동의 철회: ${CONSENTS[c.kind] ?? c.kind}`}
            question={`${
              CONSENTS[c.kind] ?? c.kind
            } 동의를 거두면 이 동의로 쓰던 기능이 바로 멈추고, 관련 정보가 지워질 수 있어요.`}
            confirmLabel="철회하기"
            onConfirm={() => withdrawConsent(c.kind)}
          />
        ))}
      <ErrorText>{action.error}</ErrorText>
      <Button label="로그아웃" tone="plain" disabled={action.busy} onPress={logout} />
      <ConfirmButton
        label="탈퇴"
        question="프로필, 사진, 테스트 결과, 매칭이 모두 바로 지워지고 되돌릴 수 없어요."
        confirmLabel="모두 지우고 탈퇴"
        onConfirm={leaveService}
      />
    </Screen>
  );
}
