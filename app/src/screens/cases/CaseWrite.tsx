import { useState } from 'react';
import { Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { casesApi, CaseInput, consentApi, LIMITS } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, ErrorText, Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { errMsg } from '../../community/ui/useLoad';
import { ConsentCard, useConsents, useNoticeCheck } from './Consent';
import { useDualEnabled } from './dualShared';
import { routeFor } from './labels';
import { Lead, MoreFields, Note, OptionRow, p, Page, Section } from './parts';

const count = (v: string, max: number) => `${v.length}/${max}자`;

export function CaseWrite() {
  const nav = useNav();
  const [f, setF] = useState({ title: '', event: '', own_view: '', partner_view: '', background: '', question: '', relationship_period: '' });
  const [mode, setMode] = useState<'SOLO' | 'DUAL'>('SOLO');
  const dualEnabled = useDualEnabled();
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const consents = useConsents();
  const st = consents.state('CASE_AI_PROCESSING');
  const { checked, toggle, clear } = useNoticeCheck(st);
  const agreed = !!st?.agreed;
  const set = (k: 'title' | 'event') => (v: string) => setF(prev => ({ ...prev, [k]: v }));
  const ok = !!(f.title.trim() && f.event.trim() && st && (checked || agreed) && !busy);

  const submit = () => run(async () => {
    // 동의 기록은 사용자가 현재 고지문에 직접 체크한 경우에만 한다.
    if (!st || (!agreed && !checked)) {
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
      clear(); // 철회하면 이전 체크는 지운다
    }
  };

  const missing = !f.title.trim() || !f.event.trim() ? '제목과 무슨 일이 있었는지 적어 주세요.' : st && !checked && !agreed ? 'AI 처리 동의가 필요해요.' : null;

  return (
    <Page>
      <Lead title="있었던 일을 적어 주세요" text={mode === 'SOLO' ? '부족한 부분이 있으면 AI가 몇 가지 더 물어본 뒤, 네 관점으로 정리해 드려요.' : undefined} />
      {dualEnabled ? (
        <Section title="누구의 이야기로 볼까요?" testID="mode-choice">
          <View accessibilityRole="radiogroup" style={p.grid}>
            <View style={p.half}><OptionRow role="radio" label="혼자" selected={mode === 'SOLO'} onPress={() => setMode('SOLO')} testID="mode-solo" /></View>
            <View style={p.half}><OptionRow role="radio" label="둘이" selected={mode === 'DUAL'} onPress={() => setMode('DUAL')} testID="mode-dual" /></View>
          </View>
          {mode === 'DUAL' ? (
            <Text style={p.small} testID="mode-dual-help">
              상대를 초대해 각자 따로 쓰면, 서로의 글은 보이지 않고 같은 점·다른 점만 나란히 보여 줘요. 상대가 연결을 확인하기 전에는 내용이 AI로 보내지지 않아요.
            </Text>
          ) : null}
        </Section>
      ) : null}
      <Note testID="guide-ab">
        <Text style={p.strong}>이름은 A/B로 써 주세요</Text>
        <Text style={p.small}>
          실명, 학교·반, 연락처 대신 “나(A)”, “상대(B)”처럼 써 주세요. 이름과 연락처 같은 정보는 서버가 한 번 더 가리지만 완벽하지 않아요.
          추측은 “추측인데”라고 적어 주세요. 하루에 2건까지 쓸 수 있어요.
        </Text>
      </Note>
      <Field label="제목" value={f.title} onChangeText={set('title')} maxLength={LIMITS.title} testID="f-title"
        accessibilityLabel="제목" hint={count(f.title, LIMITS.title)} />
      <Field label="무슨 일이 있었나요" value={f.event} onChangeText={set('event')} multiline maxLength={LIMITS.event} testID="f-event"
        accessibilityLabel="사연 내용" hint={count(f.event, LIMITS.event)} placeholder="언제, 누가, 무엇을 했는지 순서대로 적어 주세요" style={[s.input, s.multi, p.tall]} />
      <MoreFields values={f} onChange={(k, v) => setF(prev => ({ ...prev, [k]: v }))} />
      {st ? <ConsentCard st={st} checked={checked} onToggle={toggle} onWithdraw={withdraw} testPrefix="consent-ai" /> : null}
      <View style={p.gap8}>
        <ErrorText message={error ?? consents.error} />
        {missing ? <Text style={[p.small, p.center]} testID="submit-hint">{missing}</Text> : null}
        <Button title={busy ? '보내는 중…' : '분석 시작'} disabled={!ok} testID="case-submit" onPress={submit} />
      </View>
    </Page>
  );
}
