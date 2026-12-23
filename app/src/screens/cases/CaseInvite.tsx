import { useEffect, useState } from 'react';
import { Text } from 'react-native';

import { dualApi, DualInvite } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { dualMsg, DualSteps, fmtTime, isDenied, isEnded, ShareCodeButton, useDualStatus } from './dualShared';
import { Button, Card, CodeBox, ErrorText, Foot, Lead, Loading, Note, p, Page, TextLink } from './parts';

/** 초대 코드: 만들 때 한 번만 보여 준다 (다시 볼 수 없어요). 화면 상태로만 들고 있고 이동 params·저장소에 넣지 않는다. */
export function CaseInvite({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const name = getFeatureName();
  const { data, error, setError, loading, reload, clear } = useDualStatus(params.caseId);
  const [issued, setIssued] = useState<DualInvite | null>(null);
  const { busy, run } = useLock();

  useEffect(() => { if (!data || data.state === 'ENDED') setIssued(null); }, [data]);

  const fail = (e: unknown) => {
    setError(dualMsg(e));
    if (isEnded(e) || isDenied(e)) { setIssued(null); clear(); }
  };
  const issue = () => run(async () => {
    try {
      setIssued(await dualApi.invite(params.caseId));
      setError(null);
      reload();
    } catch (e) { fail(e); }
  });
  const revoke = () => run(async () => {
    try {
      await dualApi.revoke(params.caseId);
      setIssued(null);
      setError(null);
      reload();
    } catch (e) { fail(e); }
  });

  const state = data?.state;
  const open = state === 'INVITE_NEEDED' || state === 'INVITED';
  const made = !!issued || state === 'INVITED';
  const toStatus = () => nav.replace('CaseDualStatus', { caseId: params.caseId });
  return (
    <Page>
      <DualSteps state={state} />
      <Lead eyebrow={name} title="상대에게 초대 코드를 전해 주세요" />
      {open && issued ? (
        <Card testID="invite-issued">
          <CodeBox testID="invite-code">{issued.code}</CodeBox>
          <Text style={[p.small, p.center]} testID="invite-expiry">{fmtTime(issued.expires_at)}까지 쓸 수 있어요. 한 번 쓰면 끝나요.</Text>
          <ShareCodeButton code={issued.code} />
        </Card>
      ) : null}
      <Note testID="invite-guide">
        <Text style={s.body}>
          초대 코드는 이미 그 사람과 쓰고 있는 채널(직접 만나서, 메신저 등)로 직접 전해 주세요. 코드를 받은 사람이 곧 그 사람이라는 뜻은 아니라서,
          상대가 들어오면 상대가 알려 주는 연결 확인값을 입력해야 연결이 확정돼요.
        </Text>
        <Text style={p.small}>코드는 만들 때 한 번만 보여요. 새 코드를 만들면 이전 코드는 쓸 수 없어요.</Text>
      </Note>
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error} onRetry={data ? undefined : reload} />
      {state === 'ENDED' ? (
        <Card testID="invite-ended"><Text style={p.strong}>{data?.message ?? '비교할 수 없어요'}</Text></Card>
      ) : null}
      {data && !open && state !== 'ENDED' ? (
        <Card>
          <Text style={p.strong} testID="invite-joined">상대가 참여했어요. 진행 상황에서 이어가요.</Text>
          <Button title="진행 상황 보기" testID="invite-status" onPress={toStatus} />
        </Card>
      ) : null}
      {open ? (
        <>
          {!issued && state === 'INVITED' ? (
            <Text style={p.small} testID="invite-existing">
              이미 만든 코드가 있어요{data?.invite_expires_at ? ` (${fmtTime(data.invite_expires_at)}까지)` : ''}. 코드는 다시 보여 드릴 수 없어서, 필요하면 새로 만들어 주세요.
            </Text>
          ) : null}
          <Button title={busy ? '만드는 중…' : made ? '새 코드 만들기' : '초대 코드 만들기'} kind={made ? 'ghost' : 'primary'}
            testID="invite-issue" disabled={busy} onPress={issue} />
          <Foot danger={made ? <TextLink label="코드 취소하기" tone="danger" testID="invite-revoke" disabled={busy} onPress={revoke} /> : null}>
            <TextLink label="진행 상황 보기" testID="invite-status" onPress={toStatus} />
          </Foot>
        </>
      ) : null}
    </Page>
  );
}
