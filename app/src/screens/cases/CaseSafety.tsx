import { ScrollView, Text } from 'react-native';

import { casesApi, Safety, UNCERTAIN_FALLBACK } from '../../api/cases';
import { Button, Card, ErrorText, Loading, s } from '../../community/ui/kit';
import { useLoad } from '../../community/ui/useLoad';
import { useNav } from '../../community/Stack';

/** 안전 안내: 서버가 내려 준 문구와 연락처를 그대로 보여 준다. 사연 본문은 보여 주지 않는다. */
export function SafetyView({ safety, title = '먼저 안전이 중요해요' }: { safety: Safety; title?: string }) {
  // 위험 유형이 2가지 이상이면 서버가 guidance 끝에 번호 안내 문장을 붙이고 risk_note 로도 준다 (작성자 본인에게만). 같은 문장을 두 번 보이지 않는다.
  const note = safety.risk_note || null;
  const guidance = note && safety.guidance.endsWith(note) ? safety.guidance.slice(0, -note.length).trim() : safety.guidance;
  return (
    <>
      <Text style={s.h1}>{title}</Text>
      <Text style={s.body} testID="safety-guidance">{guidance}</Text>
      {note ? <Text style={[s.body, { fontWeight: '700' }]} testID="safety-risk-note">{note}</Text> : null}
      {safety.contacts.map((c, i) => (
        <Card key={i} testID={`safety-contact-${i}`}>
          <Text style={s.h2}>{c.name}</Text>
          <Text style={s.body}>{c.contact}</Text>
        </Card>
      ))}
    </>
  );
}

/** 안전 확인을 못 마쳐 분석을 멈춘 사연(SAFETY_UNCERTAIN): 차분한 안내 + 안전 안내 + 사용자가 직접 누르는 '다시 확인하기'. 자동 재시도는 없다. */
export function SafetyUncertainView({ message, safety, busy, error, onRetry }: {
  message?: string | null; safety?: Safety | null; busy?: boolean; error?: string | null; onRetry: () => void;
}) {
  return (
    <>
      <Text style={s.h1}>안전 확인이 필요해요</Text>
      <Card testID="uncertain-message">
        <Text style={s.body}>{message || UNCERTAIN_FALLBACK}</Text>
        <Text style={s.sub}>위험하다는 뜻은 아니에요. 준비가 되면 아래에서 다시 확인해 볼 수 있어요.</Text>
      </Card>
      {safety ? <SafetyView safety={safety} title="도움이 필요하다면" /> : null}
      <ErrorText message={error} />
      <Button title="다시 확인하기" testID="uncertain-retry" disabled={busy} onPress={onRetry} />
    </>
  );
}

export function CaseSafety({ params }: { params: { caseId: number; safety?: Safety } }) {
  const nav = useNav();
  const { data, error, loading } = useLoad(async () => params.safety ?? (await casesApi.get(params.caseId)).safety ?? null, [params.caseId]);
  return (
    <ScrollView contentContainerStyle={s.pad}>
      {loading ? <Loading /> : null}
      <ErrorText message={error} />
      {data ? <SafetyView safety={data} /> : null}
      <Text style={s.sub}>이 사연은 AI 분석 없이 안내만 드려요.</Text>
      <Button title="목록으로" kind="ghost" testID="safety-home" onPress={() => nav.pop()} />
    </ScrollView>
  );
}
