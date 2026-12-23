import { useState } from 'react';
import { Text, View } from 'react-native';

import { dualApi, DualStatementInput, LIMITS } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { getFeatureName } from './branding';
import { ConsentCard, isConsentError, useConsents, useNoticeCheck } from './Consent';
import { useGen } from './coupleShared';
import { dualMsg, DualSteps, isDenied, isEnded, useDualStatus } from './dualShared';
import { Button, Card, ErrorText, Lead, Loading, MoreFields, Note, p, Page } from './parts';

/** 참여한 사람(B)이 자기 입장만 쓰는 화면. 상대가 쓴 내용은 어디에도 보이지 않는다. */
export function CaseDualWrite({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const name = getFeatureName();
  const caseId = params.caseId;
  const st0 = useDualStatus(caseId);
  const [f, setF] = useState({ event: '', own_view: '', partner_view: '', background: '', question: '' });
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const gen = useGen();
  const consents = useConsents();
  const st = consents.state('CASE_AI_PROCESSING');
  const { checked, toggle, clear, grant } = useNoticeCheck(st, consents.reload);
  const agreed = !!st?.agreed;
  const canSubmit = st0.data?.me.can_submit ?? false;
  const ok = !!(f.event.trim() && st && (checked || agreed) && canSubmit && !busy);

  const submit = () => run(async () => {
    if (!st || (!agreed && !checked) || !canSubmit) return;
    const n = gen.start();
    try {
      if (!agreed) await grant();
      if (!gen.ok(n)) return; // 그사이 화면이 닫혔다: 로그아웃하고 다른 회원이 들어왔으면 이 글이 그 회원 이름으로 나간다
      const body: DualStatementInput = { event: f.event };
      (['own_view', 'partner_view', 'background', 'question'] as const).forEach(k => { if (f[k].trim()) body[k] = f[k]; });
      await dualApi.statement(caseId, body);
      if (gen.ok(n)) nav.replace('CaseDualStatus', { caseId });
    } catch (e) {
      if (!gen.ok(n)) return;
      setError(dualMsg(e));
      // 동의가 없다는 403 은 접근 거부가 아니다: 쓴 글은 두고 고지문을 다시 받는다
      if (isConsentError(e)) { clear(); consents.reload(); }
      else if (isEnded(e) || isDenied(e)) { setF({ event: '', own_view: '', partner_view: '', background: '', question: '' }); st0.reload(); }
      else consents.reload();
    }
  });
  const withdraw = async () => { if (await consents.withdraw('CASE_AI_PROCESSING')) clear(); };

  const missing = !canSubmit ? null : !f.event.trim() ? '무슨 일이 있었는지 적어 주세요.' : st && !checked && !agreed ? 'AI 처리 동의가 필요해요.' : null;

  return (
    <Page>
      <DualSteps state={st0.data?.state} />
      <Lead eyebrow={name} title="내 입장만 편하게 적어 주세요" text="내가 쓴 글은 상대에게 그대로 보이지 않아요." />
      {st0.loading && !st0.data ? <Loading /> : null}
      <ErrorText message={st0.error} onRetry={st0.data ? undefined : st0.reload} />
      {st0.data && !canSubmit ? (
        <Card testID="dw-blocked">
          <Text style={s.body}>{st0.data.state === 'ENDED' ? (st0.data.message ?? '비교할 수 없어요') : '지금은 쓸 수 없어요. 진행 상황을 확인해 주세요.'}</Text>
          <Button title="진행 상황 보기" kind="ghost" testID="dw-status" onPress={() => nav.replace('CaseDualStatus', { caseId })} />
        </Card>
      ) : null}
      <Note testID="dw-notice">
        <Text style={p.strong}>보내기 전에 읽어 주세요</Text>
        <Text style={s.body}>
          내가 쓴 내용은 이름·연락처 등을 가린 뒤 AI 분석(외부 AI 서비스)으로 보내져요. 상대에게는 내 글이 그대로 보이지 않고, 두 분의 글을 나란히 비교한 결과만 같이 볼 수 있어요.
        </Text>
        <Text style={s.body}>
          이미 외부 AI 서비스로 나간 요청은 동의를 철회하거나 비교를 끝내도 되돌릴 수 없어요. 비교를 끝내면 이 사연에서 내 진술은 남지 않아요.
        </Text>
      </Note>
      <Field label="무슨 일이 있었나요" value={f.event} onChangeText={v => setF(prev => ({ ...prev, event: v }))} multiline maxLength={LIMITS.event} testID="f-event"
        accessibilityLabel="내 입장" hint={`${f.event.length}/${LIMITS.event}자`} placeholder="언제, 누가, 무엇을 했는지 순서대로 적어 주세요" style={[s.input, s.multi, p.tall]} />
      <MoreFields values={f} onChange={(k, v) => setF(prev => ({ ...prev, [k]: v }))} />
      {st ? <ConsentCard st={st} checked={checked} onToggle={toggle} onWithdraw={withdraw} testPrefix="consent-ai" /> : null}
      <View style={p.gap10}>
        <ErrorText message={error ?? consents.error} />
        {missing ? <Text style={[p.small, p.center]} testID="submit-hint">{missing}</Text> : null}
        <Button title={busy ? '보내는 중…' : '제출하기'} disabled={!ok} testID="dw-submit" onPress={submit} />
      </View>
    </Page>
  );
}
