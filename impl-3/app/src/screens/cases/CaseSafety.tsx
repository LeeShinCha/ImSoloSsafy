import { ScrollView, Text } from 'react-native';

import { casesApi, Safety } from '../../api/cases';
import { Button, Card, ErrorText, Loading, s } from '../../ui/kit';
import { useLoad } from '../../ui/useLoad';
import { useNav } from '../../nav/Stack';

/** 안전 안내: 서버가 내려 준 문구와 연락처를 그대로 보여 준다. 사연 본문은 보여 주지 않는다. */
export function SafetyView({ safety }: { safety: Safety }) {
  return (
    <>
      <Text style={s.h1}>먼저 안전이 중요해요</Text>
      <Text style={s.body} testID="safety-guidance">{safety.guidance}</Text>
      {safety.contacts.map((c, i) => (
        <Card key={i} testID={`safety-contact-${i}`}>
          <Text style={s.h2}>{c.name}</Text>
          <Text style={s.body}>{c.contact}</Text>
        </Card>
      ))}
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
