import { useCallback, useEffect, useRef } from 'react';
import { Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { casesApi, isSafetyBlock, Safety, UNCERTAIN_FALLBACK } from '../../api/cases';
import { s } from '../../community/ui/kit';
import { useLoad } from '../../community/ui/useLoad';
import { useNav } from '../../community/Stack';
import { Button, Card, ErrorText, Lead, Loading, p, Page } from './parts';

/** 안전 때문에 막힌 오류면 안내 화면으로 보내고 true 를 준다 (부른 화면은 받아 둔 글을 비운다). 안전 전환은 CaseSafety,
 *  확인을 못 마쳤거나 다시 확인하는 중이면 CaseQuestions 가 안내하고 기다린다. 이미 떠난 화면에 늦게 온 오류로는 옮기지 않는다. */
export function useSafetyExit(caseId: number) {
  const nav = useNav();
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  return useCallback((e: unknown) => {
    if (!(e instanceof ApiError)) return false;
    const locked = e.code === 'CASE_SAFETY_LOCKED';
    if (!locked && e.code !== 'CASE_NOT_READY' && !isSafetyBlock(e.code)) return false;
    if (alive.current) nav.replace(locked ? 'CaseSafety' : 'CaseQuestions', { caseId });
    return true;
  }, [nav, caseId]);
}

/** 안전 안내: 서버가 내려 준 문구와 연락처를 그대로 보여 준다. 사연 본문은 보여 주지 않는다. */
export function SafetyView({ safety, title = '먼저 안전이 중요해요' }: { safety: Safety; title?: string }) {
  // 위험 유형이 2가지 이상이면 서버가 guidance 끝에 번호 안내 문장을 붙이고 risk_note 로도 준다 (작성자 본인에게만). 같은 문장을 두 번 보이지 않는다.
  const note = safety.risk_note || null;
  const guidance = note && safety.guidance.endsWith(note) ? safety.guidance.slice(0, -note.length).trim() : safety.guidance;
  return (
    <>
      <Lead title={title} />
      <Text style={s.body} testID="safety-guidance">{guidance}</Text>
      {note ? <Text style={p.strong} testID="safety-risk-note">{note}</Text> : null}
      {safety.contacts.length > 0 ? (
        <View style={p.grid}>
          {safety.contacts.map((c, i) => (
            <View key={i} style={p.wideHalf}>
              <Card testID={`safety-contact-${i}`} style={[p.grow, p.gap4]}>
                <Text style={p.tileTitle}>{c.name}</Text>
                <Text selectable style={p.contact}>{c.contact}</Text>
              </Card>
            </View>
          ))}
        </View>
      ) : null}
    </>
  );
}

/** 안전 확인을 못 마쳐 분석을 멈춘 사연(SAFETY_UNCERTAIN): 차분한 안내 + 안전 안내 + 사용자가 직접 누르는 '다시 확인하기'. 자동 재시도는 없다. */
export function SafetyUncertainView({ message, safety, busy, error, onRetry }: {
  message?: string | null; safety?: Safety | null; busy?: boolean; error?: string | null; onRetry: () => void;
}) {
  return (
    <>
      <Lead title="안전 확인이 필요해요" />
      <Card testID="uncertain-message">
        <Text style={s.body}>{message || UNCERTAIN_FALLBACK}</Text>
        <Text style={p.small}>위험하다는 뜻은 아니에요. 준비가 되면 아래에서 다시 확인해 볼 수 있어요.</Text>
      </Card>
      {safety ? <SafetyView safety={safety} title="도움이 필요하다면" /> : null}
      <ErrorText message={error} />
      <Button title="다시 확인하기" testID="uncertain-retry" disabled={busy} onPress={onRetry} />
    </>
  );
}

export function CaseSafety({ params }: { params: { caseId: number; safety?: Safety } }) {
  const nav = useNav();
  const { data, error, loading, reload } = useLoad(async () => params.safety ?? (await casesApi.get(params.caseId)).safety ?? null, [params.caseId]);
  return (
    <Page>
      {loading ? <Loading /> : null}
      <ErrorText message={error} onRetry={reload} />
      {data ? <SafetyView safety={data} /> : null}
      <Text style={p.small}>이 사연은 AI 분석 없이 안내만 드려요.</Text>
      <Button title="목록으로" kind="ghost" testID="safety-home" onPress={() => nav.pop()} />
    </Page>
  );
}
