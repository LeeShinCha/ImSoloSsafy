import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { casesApi, CaseInput, consentApi, LIMITS } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, ErrorText, Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { errMsg } from '../../community/ui/useLoad';
import { ConsentCard, useConsents } from './Consent';
import { useDualEnabled } from './dualShared';
import { routeFor } from './labels';

const count = (v: string, max: number) => `${v.length}/${max}자`;

export function CaseWrite() {
  const nav = useNav();
  const [f, setF] = useState({ title: '', event: '', own_view: '', partner_view: '', background: '', question: '', relationship_period: '' });
  const [mode, setMode] = useState<'SOLO' | 'DUAL'>('SOLO');
  const dualEnabled = useDualEnabled();
  const [agree, setAgree] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const consents = useConsents();
  const st = consents.state('CASE_AI_PROCESSING');
  const agreed = !!st?.agreed;
  const set = (k: keyof typeof f) => (v: string) => setF(p => ({ ...p, [k]: v }));
  const ok = !!(f.title.trim() && f.event.trim() && st && (agree || agreed) && !busy);

  const submit = () => run(async () => {
    // 동의 기록은 사용자가 현재 고지문에 직접 체크한 경우에만 한다.
    if (!st || (!agreed && !agree)) {
      return;
    }
    try {
      if (!agreed) {
        await consentApi.grant('CASE_AI_PROCESSING', st.current_version);
      }
      const body: CaseInput = { title: f.title, event: f.event };
      if (mode === 'DUAL') body.mode = 'DUAL';
      (['own_view', 'partner_view', 'background', 'question', 'relationship_period'] as const).forEach(k => {
        if (f[k].trim()) body[k] = f[k];
      });
      const c = await casesApi.create(body);
      nav.replace(mode === 'DUAL' ? 'CaseInvite' : routeFor(c.status), { caseId: c.id });
    } catch (e) {
      if (e instanceof ApiError && (e.code === 'CONSENT_REQUIRED' || e.code === 'CONSENT_VERSION_INVALID')) {
        setError('AI 분석 동의를 확인해 주세요. 고지문이 바뀌었다면 다시 읽고 동의해야 해요.');
        consents.reload();
      } else {
        setError(errMsg(e)); // CASE_LIMIT 은 '오늘은 사연을 2건까지…' 문구로 나온다
      }
    }
  });

  const withdraw = async () => {
    if (await consents.withdraw('CASE_AI_PROCESSING')) {
      setAgree(false); // 철회하면 이전 체크는 지운다
    }
  };

  return (
    <ScrollView contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Text style={s.h1}>사연 쓰기</Text>
      {dualEnabled ? (
        <Card testID="mode-choice">
          <Text style={s.h2}>누구의 이야기로 볼까요?</Text>
          <View style={s.row}>
            <Chip label="혼자" selected={mode === 'SOLO'} onPress={() => setMode('SOLO')} testID="mode-solo" />
            <Chip label="둘이" selected={mode === 'DUAL'} onPress={() => setMode('DUAL')} testID="mode-dual" />
          </View>
          {mode === 'DUAL' ? (
            <Text style={s.sub} testID="mode-dual-help">
              상대를 초대해 각자 따로 쓰면, 서로의 글은 보이지 않고 같은 점·다른 점만 나란히 보여 줘요. 상대가 연결을 확인하기 전에는 내용이 AI로 보내지지 않아요.
            </Text>
          ) : null}
        </Card>
      ) : null}
      <Card testID="guide-ab">
        <Text style={s.h2}>이름은 A/B로 써 주세요</Text>
        <Text style={s.body}>
          실명, 학교·반, 연락처 대신 “나(A)”, “상대(B)”처럼 써 주세요. 이름과 연락처 같은 정보는 서버가 한 번 더 가리지만 완벽하지 않아요.
          추측은 “추측인데”라고 적어 주세요. 하루에 2건까지 쓸 수 있어요.
        </Text>
      </Card>
      <Field label="제목" value={f.title} onChangeText={set('title')} maxLength={LIMITS.title} testID="f-title"
        accessibilityLabel="제목" hint={count(f.title, LIMITS.title)} />
      <Field label="무슨 일이 있었나요" value={f.event} onChangeText={set('event')} multiline maxLength={LIMITS.event} testID="f-event"
        accessibilityLabel="사연 내용" hint={count(f.event, LIMITS.event)} />
      <Field label="내 생각 (선택)" value={f.own_view} onChangeText={set('own_view')} multiline maxLength={LIMITS.own_view} testID="f-own"
        accessibilityLabel="내 생각" hint={count(f.own_view, LIMITS.own_view)} />
      <Field label="상대 입장 (선택, 아는 만큼만)" value={f.partner_view} onChangeText={set('partner_view')} multiline
        maxLength={LIMITS.partner_view} testID="f-partner" accessibilityLabel="상대 입장" hint={count(f.partner_view, LIMITS.partner_view)} />
      <Field label="배경 (선택)" value={f.background} onChangeText={set('background')} multiline maxLength={LIMITS.background}
        testID="f-bg" accessibilityLabel="배경" hint={count(f.background, LIMITS.background)} />
      <Field label="알고 싶은 것 (선택)" value={f.question} onChangeText={set('question')} multiline maxLength={LIMITS.question}
        testID="f-q" accessibilityLabel="알고 싶은 것" hint={count(f.question, LIMITS.question)} />
      <Field label="만난 기간 (선택)" value={f.relationship_period} onChangeText={set('relationship_period')} maxLength={100}
        testID="f-period" accessibilityLabel="만난 기간" />

      {st ? <ConsentCard st={st} checked={agree} onToggle={() => setAgree(v => !v)} onWithdraw={withdraw} testPrefix="consent-ai" /> : null}
      <ErrorText message={error ?? consents.error} />
      <Button title={busy ? '보내는 중…' : '분석 시작'} disabled={!ok} testID="case-submit" onPress={submit} />
    </ScrollView>
  );
}
