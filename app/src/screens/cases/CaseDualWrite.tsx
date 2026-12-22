import { useState } from 'react';
import { ScrollView, Text } from 'react-native';

import { dualApi, consentApi, DualStatementInput, LIMITS } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, ErrorText, Field, Loading, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { ConsentCard, useConsents } from './Consent';
import { dualMsg, isDenied, isEnded, useDualStatus } from './dualShared';

const count = (v: string, max: number) => `${v.length}/${max}자`;

/** 참여한 사람(B)이 자기 입장만 쓰는 화면. 상대가 쓴 내용은 어디에도 보이지 않는다. */
export function CaseDualWrite({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const name = getFeatureName();
  const caseId = params.caseId;
  const st0 = useDualStatus(caseId);
  const [f, setF] = useState({ event: '', own_view: '', partner_view: '', background: '', question: '' });
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const consents = useConsents();
  const st = consents.state('CASE_AI_PROCESSING');
  const agreed = !!st?.agreed;
  const set = (k: keyof typeof f) => (v: string) => setF(p => ({ ...p, [k]: v }));
  const canSubmit = st0.data?.me.can_submit ?? false;
  const ok = !!(f.event.trim() && st && (agree || agreed) && canSubmit && !busy);

  const submit = () => run(async () => {
    if (!st || (!agreed && !agree) || !canSubmit) return;
    try {
      if (!agreed) await consentApi.grant('CASE_AI_PROCESSING', st.current_version);
      const body: DualStatementInput = { event: f.event };
      (['own_view', 'partner_view', 'background', 'question'] as const).forEach(k => { if (f[k].trim()) body[k] = f[k]; });
      await dualApi.statement(caseId, body);
      nav.replace('CaseDualStatus', { caseId });
    } catch (e) {
      setError(dualMsg(e));
      if (isEnded(e) || isDenied(e)) { setF({ event: '', own_view: '', partner_view: '', background: '', question: '' }); st0.reload(); }
      else if (consents) consents.reload();
    }
  });
  const withdraw = async () => { if (await consents.withdraw('CASE_AI_PROCESSING')) setAgree(false); };

  return (
    <ScrollView contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Text style={s.h1}>{name} · 내 입장 쓰기</Text>
      {st0.loading && !st0.data ? <Loading /> : null}
      <ErrorText message={st0.error} />
      {st0.data && !canSubmit ? (
        <Card testID="dw-blocked">
          <Text style={s.body}>{st0.data.state === 'ENDED' ? (st0.data.message ?? '비교할 수 없어요') : '지금은 쓸 수 없어요. 진행 상황을 확인해 주세요.'}</Text>
          <Button title="진행 상황 보기" kind="ghost" testID="dw-status" onPress={() => nav.replace('CaseDualStatus', { caseId })} />
        </Card>
      ) : null}
      <Card testID="dw-notice">
        <Text style={s.h2}>보내기 전에 읽어 주세요</Text>
        <Text style={s.body}>
          내가 쓴 내용은 이름·연락처 등을 가린 뒤 AI 분석(외부 AI 서비스)으로 보내져요. 상대에게는 내 글이 그대로 보이지 않고, 두 분의 글을 나란히 비교한 결과만 같이 볼 수 있어요.
        </Text>
        <Text style={s.body}>
          이미 외부 AI 서비스로 나간 요청은 동의를 철회하거나 비교를 끝내도 되돌릴 수 없어요. 비교를 끝내면 이 사연에서 내 진술은 남지 않아요.
        </Text>
      </Card>
      <Field label="무슨 일이 있었나요" value={f.event} onChangeText={set('event')} multiline maxLength={LIMITS.event} testID="f-event"
        accessibilityLabel="내 입장" hint={count(f.event, LIMITS.event)} />
      <Field label="내 생각 (선택)" value={f.own_view} onChangeText={set('own_view')} multiline maxLength={LIMITS.own_view} testID="f-own"
        accessibilityLabel="내 생각" hint={count(f.own_view, LIMITS.own_view)} />
      <Field label="상대 입장 (선택, 아는 만큼만)" value={f.partner_view} onChangeText={set('partner_view')} multiline maxLength={LIMITS.partner_view}
        testID="f-partner" accessibilityLabel="상대 입장" hint={count(f.partner_view, LIMITS.partner_view)} />
      <Field label="배경 (선택)" value={f.background} onChangeText={set('background')} multiline maxLength={LIMITS.background} testID="f-bg"
        accessibilityLabel="배경" hint={count(f.background, LIMITS.background)} />
      <Field label="알고 싶은 것 (선택)" value={f.question} onChangeText={set('question')} multiline maxLength={LIMITS.question} testID="f-q"
        accessibilityLabel="알고 싶은 것" hint={count(f.question, LIMITS.question)} />
      {st ? <ConsentCard st={st} checked={agree} onToggle={() => setAgree(v => !v)} onWithdraw={withdraw} testPrefix="consent-ai" /> : null}
      <ErrorText message={error ?? consents.error} />
      <Button title={busy ? '보내는 중…' : '제출하기'} disabled={!ok} testID="dw-submit" onPress={submit} />
    </ScrollView>
  );
}
