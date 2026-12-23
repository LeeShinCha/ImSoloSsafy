import { useEffect, useState } from 'react';
import { Text, View } from 'react-native';

import { casesApi, CaseInput, LIMITS } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Field, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { errMsg } from '../../community/ui/useLoad';
import { CastExample, CastGuide, CastSection, checkCount, EXAMPLE } from './CaseCast';
import { CasePlus } from './CasePlus';
import { ConsentCard, isConsentError, useConsents, useNoticeCheck } from './Consent';
import { confirmAlert, useGen } from './coupleShared';
import { Cast, EMPTY_FIELDS, park, parkedDraft } from './draft';
import { useSwitches } from './dualShared';
import { routeFor } from './labels';
import { Button, ErrorText, Lead, MoreFields, Note, OptionRow, p, Page, Section } from './parts';
import { isPlusRequired, plusMsg, usePlus } from './plusShared';

const count = (v: string, max: number) => `${v.length}/${max}자`;

export function CaseWrite() {
  const nav = useNav();
  const [kept] = useState(parkedDraft); // 플러스 화면에서 '뒤로' 로 나갔다가 돌아왔으면 쓰던 글
  const [f, setF] = useState(kept?.f ?? EMPTY_FIELDS);
  const [mode, setMode] = useState<'SOLO' | 'DUAL'>('SOLO');
  const switches = useSwitches();
  const dualEnabled = switches.dual;
  const plus = usePlus(switches.plus);
  const [cast, setCast] = useState<Cast>(kept?.cast ?? 'TWO');
  const [headcount, setHeadcount] = useState(kept?.count ?? '');
  const [plusView, setPlusView] = useState<'open' | 'expired' | null>(null); // 플러스 화면을 대신 보여 주는 중. 쓰던 글은 이 화면이 그대로 들고 있다
  const [returned, setReturned] = useState(false);
  const asking = plus.on && mode === 'SOLO'; // 스위치가 꺼졌거나 둘이 쓰기면 인원을 묻지도 보내지도 않는다
  const many = asking && cast === 'MANY';
  const people = checkCount(headcount, plus.data?.plan);
  // 이어 쓰는 글은 스위치를 읽기 전에도 '셋 이상'이다. 인원 없이 두 사람 사연으로 나가지 않게, 모르는 동안은 막고 꺼져 있으면 바뀐 것을 알린다.
  const wantsMany = mode === 'SOLO' && cast === 'MANY';
  const dropped = wantsMany && switches.ready && !plus.on;
  const unsure = wantsMany && !dropped && !plus.data;
  const retry = !unsure ? null : switches.failed ? switches.reload : plus.error ? plus.reload : null;
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const gen = useGen();
  const consents = useConsents();
  const st = consents.state('CASE_AI_PROCESSING');
  const { checked, toggle, clear, grant } = useNoticeCheck(st, consents.reload);
  const agreed = !!st?.agreed;
  const set = (k: 'title' | 'event') => (v: string) => setF(prev => ({ ...prev, [k]: v }));
  const ok = !!(f.title.trim() && f.event.trim() && st && (checked || agreed) && !busy && !unsure && !(many && people.hint));
  // 넘길 글은 플러스 화면을 보여 주는 동안에만 둔다. effect 에서 두므로, 이 화면이 닫힌 뒤에 온 응답(402)은 글을 다시 꺼내 두지 못한다.
  useEffect(() => {
    if (plusView) park({ f, cast, count: headcount });
    return () => park(null);
  }, [plusView, f, cast, headcount]);

  const closePlus = () => {
    setPlusView(null);
    setReturned(true);
  };
  const pickMany = () => {
    if (plus.active) { setCast('MANY'); return; }
    plus.reload(); // 다른 기기에서 이미 시작했을 수 있다
    setPlusView('open');
  };
  const fillExample = () => {
    const fill = () => {
      setF(prev => ({ ...prev, title: EXAMPLE.title, event: EXAMPLE.event }));
      setHeadcount(EXAMPLE.count);
    };
    if (f.title.trim() || f.event.trim()) confirmAlert('예시로 바꿀까요?', '지금 쓴 제목과 내용이 지워지고, 되돌릴 수 없어요.', '예시로 바꾸기', fill);
    else fill();
  };

  const submit = () => run(async () => {
    // 동의 기록은 사용자가 현재 고지문에 직접 체크한 경우에만 한다.
    if (!st || (!agreed && !checked)) {
      return;
    }
    const n = gen.start();
    try {
      if (!agreed) await grant();
      if (!gen.ok(n)) return; // 그사이 화면이 닫혔다: 로그아웃하고 다른 회원이 들어왔으면 이 글이 그 회원 이름으로 나간다
      const body: CaseInput = { title: f.title, event: f.event };
      if (mode === 'DUAL') body.mode = 'DUAL';
      if (many && people.n) body.headcount = people.n;
      (['own_view', 'partner_view', 'background', 'question', 'relationship_period'] as const).forEach(k => {
        if (f[k].trim()) body[k] = f[k];
      });
      const c = await casesApi.create(body);
      if (gen.ok(n)) nav.replace(mode === 'DUAL' ? 'CaseInvite' : routeFor(c.status), { caseId: c.id });
    } catch (e) {
      if (!gen.ok(n)) return;
      if (isConsentError(e)) {
        setError('AI 분석 동의를 확인해 주세요. 고지문이 바뀌었다면 다시 읽고 동의해야 해요.');
        clear();
        consents.reload();
      } else if (isPlusRequired(e)) { // 그사이 이용이 끝났거나 취소했다: 글을 지키면서 플러스 화면으로
        await plus.reload();
        setError(null);
        setPlusView('expired');
      } else {
        setError(many ? plusMsg(e) : errMsg(e)); // CASE_LIMIT 은 '오늘은 사연을 2건까지…' 문구로 나온다
      }
    }
  });

  const withdraw = async () => {
    if (await consents.withdraw('CASE_AI_PROCESSING')) {
      clear(); // 철회하면 이전 체크는 지운다
    }
  };

  const missing = unsure ? (retry ? '셋 이상 나오는 사연을 쓸 수 있는지 확인하지 못했어요.' : '셋 이상 나오는 사연을 쓸 수 있는지 확인하고 있어요…')
    : many && people.hint ? people.hint : !f.title.trim() || !f.event.trim() ? '제목과 무슨 일이 있었는지 적어 주세요.' : st && !checked && !agreed ? 'AI 처리 동의가 필요해요.' : null;

  if (plusView && plus.on) {
    return <CasePlus plus={plus} drafting expired={plusView === 'expired'} onClose={closePlus} onWrite={() => { closePlus(); setCast('MANY'); }} />;
  }
  return (
    <Page>
      <Lead title="있었던 일을 적어 주세요" text={mode === 'SOLO' ? '부족한 부분이 있으면 AI가 몇 가지 더 물어본 뒤, 네 관점으로 정리해 드려요.' : undefined} />
      {dualEnabled ? (
        <Section title="누구의 이야기로 볼까요?" testID="mode-choice">
          <View accessibilityRole="radiogroup" style={p.grid}>
            <View style={p.pair}><OptionRow role="radio" label="혼자" text="내 이야기만으로 살펴봐요" selected={mode === 'SOLO'} onPress={() => setMode('SOLO')} testID="mode-solo" /></View>
            <View style={p.pair}><OptionRow role="radio" label="둘이" text="각자 쓰고 나란히 비교해요" selected={mode === 'DUAL'} onPress={() => setMode('DUAL')} testID="mode-dual" /></View>
          </View>
          {mode === 'DUAL' ? (
            <Text style={p.small} testID="mode-dual-help">
              상대를 초대해 각자 따로 쓰면, 서로의 글은 보이지 않고 같은 점·다른 점만 나란히 보여 줘요. 상대가 연결을 확인하기 전에는 내용이 AI로 보내지지 않아요.
            </Text>
          ) : null}
        </Section>
      ) : null}
      {asking ? (
        <CastSection cast={cast} count={headcount} plus={plus} clarify={dualEnabled} focus={returned} onTwo={() => setCast('TWO')} onMany={pickMany} onCount={setHeadcount} />
      ) : null}
      {many ? (
        <>
          <CastGuide n={people.n} />
          <CastExample filled={f.title === EXAMPLE.title && f.event === EXAMPLE.event} onFill={fillExample} />
        </>
      ) : (
        <Note testID="guide-ab">
          <Text style={p.strong}>이름은 A/B로 써 주세요</Text>
          <Text style={p.small}>
            실명, 학교·반, 연락처 대신 “나(A)”, “상대(B)”처럼 써 주세요. 이름과 연락처 같은 정보는 서버가 한 번 더 가리지만 완벽하지 않아요.
            추측은 “추측인데”라고 적어 주세요. 하루에 2건까지 쓸 수 있어요.
          </Text>
        </Note>
      )}
      <Field label="제목" value={f.title} onChangeText={set('title')} maxLength={LIMITS.title} testID="f-title"
        accessibilityLabel="제목" hint={count(f.title, LIMITS.title)} placeholder="예: 약속 시간에 늦고도 말이 없었어요" />
      <Field label="무슨 일이 있었나요" value={f.event} onChangeText={set('event')} multiline maxLength={LIMITS.event} testID="f-event"
        accessibilityLabel="사연 내용" hint={count(f.event, LIMITS.event)} placeholder="언제, 누가, 무엇을 했는지 순서대로 적어 주세요" style={[s.input, s.multi, p.tall]} />
      <MoreFields values={f} onChange={(k, v) => setF(prev => ({ ...prev, [k]: v }))} />
      {st ? <ConsentCard st={st} checked={checked} onToggle={toggle} onWithdraw={withdraw} testPrefix="consent-ai" /> : null}
      <View style={p.gap10}>
        <ErrorText message={error ?? consents.error} />
        {dropped ? <Note testID="cast-dropped"><Text style={s.body}>지금은 셋 이상 나오는 사연을 쓸 수 없어서 ‘둘만 나와요’로 바꿨어요.</Text></Note> : null}
        {missing ? <Text style={[p.small, p.center]} testID="submit-hint">{missing}</Text> : null}
        {retry ? <Button title="다시 불러오기" kind="ghost" testID="cast-retry" onPress={retry} /> : null}
        <Button title={busy ? '보내는 중…' : '분석 시작'} disabled={!ok} testID="case-submit" onPress={submit} />
      </View>
    </Page>
  );
}
