import { useState } from 'react';

import { api, unwrap } from '../api/client';
import { tokens } from '../api/tokens';
import { CONSENT_WITHDRAW_NOTE, CONSENTS, MATCHING_CONSENTS } from '../labels';
import { useNav } from '../nav';
import type { ConsentKind } from '../ui/ConsentCard';
import { useAction, useLoad } from '../ui/hooks';
import {
  Body,
  Button,
  Card,
  Choice,
  ConfirmButton,
  ErrorText,
  Group,
  Hint,
  LinkRow,
  List,
  Loading,
  Screen,
  Title,
} from '../ui/kit';

// 이용 제한 중에는 403 이다. 그래도 제재 사유·동의 철회·탈퇴는 열려야 해서 null 로 받는다
const loadSettings = () => unwrap(api.GET('/api/v1/me/match-settings')).catch(() => null);

const load = async () => {
  const [consents, sanctions, settings] = await Promise.all([
    unwrap(api.GET('/api/v1/me/consents')),
    unwrap(api.GET('/api/v1/me/sanctions')),
    loadSettings(),
  ]);
  return { consents, sanctions: sanctions.filter(s => s.active), settings };
};

const loadRelationship = () => unwrap(api.GET('/api/v1/me/relationship'));

function RelationshipChoice({ onSaved }: { onSaved: () => Promise<void> }) {
  const nav = useNav();
  const action = useAction();
  const { data, setData, error } = useLoad(loadRelationship);
  return (
    <Group label="연애 상태" hint="커플이나 나중에 선택하기를 고르면 참여 중인 블라인드 방에서 나가요. 커플을 고르면 연애 추천 참여도 꺼져요. 이미 이어진 매칭은 그대로예요.">
      <Choice
        options={[['SOLO', '솔로'], ['COUPLE', '커플'], ['LATER', '나중에 선택하기']] as const}
        value={data?.status ?? null}
        onChange={status => {
          if (!status || action.busy) return;
          action.run(async () => {
            const saved = await unwrap(api.POST('/api/v1/me/relationship', { body: { status } }));
            setData(saved);
            if (saved.status === 'SOLO') nav.push({ name: 'profile' });
            else await onSaved();
          });
        }}
      />
      <ErrorText>{error || action.error}</ErrorText>
    </Group>
  );
}

export function Me({ onSignedOut }: { onSignedOut: () => void }) {
  const nav = useNav();
  const { data, error, reload, setData } = useLoad(load);
  const action = useAction();
  const [withdrawn, setWithdrawn] = useState<Set<string>>(new Set()); // 이 화면에서 방금 철회한 동의
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const withdrawConsent = (kind: string) =>
    action.run(async () => {
      const consents = await unwrap(
        api.DELETE('/api/v1/me/consents/{kind}', {
          params: { path: { kind: kind as ConsentKind } },
        }),
      );
      setData({ ...data, consents });
      setWithdrawn(new Set([...withdrawn, kind]));
    });
  const agreeConsent = (kind: string) =>
    action.run(async () => {
      const consents = await unwrap(api.POST('/api/v1/me/consents', { body: { kind: kind as ConsentKind } }));
      setData({ ...data, consents });
    });
  const agreedKinds = new Set(data.consents.filter(c => c.agreed).map(c => c.kind));
  // 구현점 1 선택 동의는 늘 보여 주고(철회 ↔ 다시 동의), 그 밖의 선택 동의는 동의한 것만 철회 버튼으로 보여 준다
  const managed = [
    ...MATCHING_CONSENTS,
    ...data.consents
      .filter(c => c.agreed && !c.required && !(MATCHING_CONSENTS as readonly string[]).includes(c.kind))
      .map(c => c.kind),
  ];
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
  const { settings } = data;
  const status = !settings
    ? '지금은 확인할 수 없어요'
    : settings.mode !== 'MATCHING' ? '참여 안 함' : settings.paused ? '쉬는 중' : '참여 중';
  // 처음 로딩 화면으로 돌아가지 않게 매칭 상태만 다시 읽는다
  const reloadSettings = async () => {
    const next = await loadSettings();
    setData(d => d && { ...d, settings: next });
  };

  return (
    <Screen title="내 정보">
      <RelationshipChoice onSaved={reloadSettings} />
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
      {settings && settings.mode !== 'MATCHING' && (
        <Button label="매칭 참여하기" onPress={() => nav.push({ name: 'join' })} />
      )}
      <Hint>매칭: {status}</Hint>
      <List>
        <LinkRow label="프로필" value="사진 포함" onPress={() => nav.push({ name: 'profile' })} />
        <LinkRow label="내 특성" onPress={() => nav.push({ name: 'traits' })} />
        <LinkRow label="이상형" onPress={() => nav.push({ name: 'preferences' })} />
        <LinkRow label="이상형 우선순위" onPress={() => nav.push({ name: 'priorities' })} />
        <LinkRow label="양보할 수 없는 가치관" onPress={() => nav.push({ name: 'dealbreakers' })} />
      </List>
      <Group label="동의 관리" hint="실수로 철회했으면 같은 자리의 ‘다시 동의하기’를 누르면 돼요.">
        {managed.map(kind => {
          const name = CONSENTS[kind] ?? kind;
          return agreedKinds.has(kind) ? (
            <ConfirmButton
              key={kind}
              label={`동의 철회: ${name}`}
              question={`${name} 동의를 거두면 이 동의로 쓰던 기능이 바로 멈춰요. ${
                CONSENT_WITHDRAW_NOTE[kind] ?? '관련 정보가 지워질 수 있어요.'
              }`}
              confirmLabel="철회하기"
              onConfirm={() => withdrawConsent(kind)}
            />
          ) : (
            <Button
              key={kind}
              label={`${withdrawn.has(kind) ? '다시 동의하기' : '동의하기'}: ${name}`}
              tone="plain"
              disabled={action.busy}
              onPress={() => agreeConsent(kind)}
            />
          );
        })}
      </Group>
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
