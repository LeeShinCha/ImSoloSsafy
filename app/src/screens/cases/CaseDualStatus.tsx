import { useState } from 'react';
import { ActivityIndicator, Text } from 'react-native';

import { dualApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { color, Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { dualMsg, DualSteps, isDenied, isEnded, LinkCodeCard, useDualStatus } from './dualShared';
import { routeFor } from './labels';
import { Button, Card, ErrorText, Foot, Lead, Loading, Note, p, Page, Split, TextLink } from './parts';
import { SafetyView } from './CaseSafety';

/** 공통 진행 상태만 보여 준다. 상대의 진술·제출 여부·위험 유형·종료 사유·누가 멈췄는지는 보여 주지 않는다. */
export function CaseDualStatus({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const name = getFeatureName();
  const caseId = params.caseId;
  const { data, error, setError, loading, reload, clear, put } = useDualStatus(caseId);
  const [code, setCode] = useState('');
  const [askEnd, setAskEnd] = useState(false);
  const { busy, run } = useLock();

  const fail = (e: unknown) => {
    setError(dualMsg(e));
    if (isEnded(e) || isDenied(e)) { setCode(''); clear(); reload(); }
  };
  const confirm = () => run(async () => {
    if (!code.trim()) return;
    try {
      put(await dualApi.confirm(caseId, code.trim()));
      setCode('');
    } catch (e) { setCode(''); fail(e); }
  });
  const renew = () => run(async () => {
    try { put(await dualApi.renew(caseId)); } catch (e) { fail(e); }
  });
  const end = () => run(async () => {
    try {
      put(await dualApi.withdraw(caseId)); // 응답은 ENDED: 확인값·비교 문장은 비워진다
      setAskEnd(false);
      setCode('');
    } catch (e) { setAskEnd(false); fail(e); }
  });
  const solo = () => run(async () => {
    try {
      const c = await dualApi.solo(caseId);
      nav.replace(routeFor(c.status, c.mode), { caseId: c.id });
    } catch (e) { fail(e); }
  });

  const st = data?.state;
  const me = data?.me;
  const isA = me?.side === 'A';
  const canEnd = me?.can_withdraw && st !== 'ENDED';
  const write = me?.can_submit ? <Button title="내 입장 쓰기" testID="dual-write" onPress={() => nav.push('CaseDualWrite', { caseId })} /> : null;
  return (
    <Page>
      <DualSteps state={st} />
      <Lead eyebrow={name} text="각자 따로 쓰고, 같은 점과 다른 점을 나란히 봐요." />
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error} onRetry={data ? undefined : reload} />
      {st === 'ENDED' ? (
        <Note testID="dual-ended">
          <Text style={p.strong}>{data?.message ?? '비교할 수 없어요'}</Text>
          {data?.notice ? <Text style={s.body} testID="dual-notice">{data.notice}</Text> : null}
        </Note>
      ) : null}
      {data?.safety ? <SafetyView safety={data.safety} title="도움이 필요하다면" /> : null}

      {st === 'INVITE_NEEDED' || st === 'INVITED' ? (
        <Card>
          <Split action={me?.can_invite ? <Button title="초대 코드 관리" testID="dual-invite" onPress={() => nav.push('CaseInvite', { caseId })} /> : null}>
            <Text style={p.strong} testID="dual-wait-join">{st === 'INVITED' ? '초대 코드를 보냈어요. 상대가 코드를 입력하면 이어서 진행돼요.' : '먼저 상대를 초대해 주세요.'}</Text>
          </Split>
        </Card>
      ) : null}
      {st === 'JOINED' ? (
        isA ? (
          <Card testID="dual-confirm">
            <Text style={p.strong}>상대의 연결 확인값 입력</Text>
            <Text style={p.small}>참여한 분이 이미 쓰는 채널로 알려 준 확인값을 입력해 주세요. 상대가 맞는지 확인한 뒤에만 내용이 AI로 보내져요.</Text>
            <Field label="연결 확인값" value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} maxLength={20}
              testID="confirm-code" accessibilityLabel="연결 확인값" />
            <Button title={busy ? '확인하는 중…' : '확인하기'} testID="confirm-submit" disabled={busy || !code.trim() || !me?.can_confirm} onPress={confirm} />
          </Card>
        ) : (
          <>
            <LinkCodeCard code={data?.link_code} canRenew={!!me?.can_renew_link} busy={busy} onRenew={renew} />
            {write}
          </>
        )
      ) : null}
      {st === 'CONFIRMED' ? (
        <Card>
          <Text style={p.strong} testID="dual-confirmed">연결이 확인됐어요. 두 분의 입장이 모이면 안전 확인 뒤에 비교가 시작돼요.</Text>
          {write}
        </Card>
      ) : null}
      {st === 'CHECKING' ? (
        <Note>
          <ActivityIndicator aria-hidden color={color.primary} />
          <Text style={[p.strong, p.center]} testID="dual-checking">{data?.checking === 'COMPARING' ? '두 입장을 비교하고 있어요.' : '안전을 확인하고 있어요. 잠시 걸릴 수 있어요.'}</Text>
          <Text style={[p.small, p.center]}>화면을 나가도 계속 진행돼요.</Text>
        </Note>
      ) : null}
      {st === 'COMPARED' || st === 'HELD' ? (
        <Card>
          <Split action={me?.can_view_compare ? <Button title="결과 보기" testID="dual-compare" onPress={() => nav.push('CaseCompare', { caseId })} /> : null}>
            <Text style={p.strong} testID="dual-ready">{st === 'HELD' ? '이번에는 비교 결과를 드릴 수 없어요.' : '비교 결과가 나왔어요.'}</Text>
          </Split>
        </Card>
      ) : null}
      {st === 'ENDED' && me?.can_start_solo ? (
        <Card>
          <Split action={<Button title={busy ? '시작하는 중…' : '내 진술로 혼자 분석 시작'} testID="dual-solo" disabled={busy} onPress={solo} />}>
            <Text style={p.small}>새 분석에는 내 진술만 복사돼요. 상대 진술은 복사되지 않아요.</Text>
          </Split>
        </Card>
      ) : null}

      <Foot danger={canEnd && !askEnd ? (
        <TextLink label={isA ? '비교 끝내기 (사연은 그대로)' : '그만두기 (내 진술은 남지 않아요)'} tone="danger" testID="dual-end" onPress={() => setAskEnd(true)} />
      ) : null}>
        {data ? <TextLink label="새로고침" testID="dual-reload" disabled={loading} onPress={reload} /> : null}
      </Foot>
      {canEnd && askEnd ? (
        <Card testID="dual-end-confirm">
          <Text style={s.body}>{isA ? '비교만 끝나요, 사연은 그대로 남아요. 이 비교는 다시 이어갈 수 없어요.' : '비교가 끝나고, 내 진술은 남지 않아요.'}</Text>
          <Button title={busy ? '끝내는 중…' : '비교 끝내기'} kind="danger" testID="dual-end-yes" disabled={busy} onPress={end} />
          <Button title="계속하기" kind="ghost" testID="dual-end-no" onPress={() => setAskEnd(false)} />
        </Card>
      ) : null}
    </Page>
  );
}
