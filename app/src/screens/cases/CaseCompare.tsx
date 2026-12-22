import { Text } from 'react-native';
import { ScrollView } from 'react-native';

import { COMPARE_DISCLAIMER, dualApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, ErrorText, Loading, s } from '../../community/ui/kit';
import { getFeatureName } from './branding';
import { SafetyView } from './CaseSafety';
import { useGuardedLoad } from './dualShared';

function List({ id, title, items }: { id: string; title: string; items: string[] }) {
  return (
    <Card testID={`cmp-${id}`}>
      <Text style={s.h2}>{title}</Text>
      {items.length === 0 ? <Text style={s.sub}>해당하는 내용이 없어요.</Text> : items.map((t, i) => <Text key={i} style={s.body} testID={`cmp-${id}-${i}`}>• {t}</Text>)}
    </Card>
  );
}

/** 비교 결과: 서버가 준 같은/다른/확인 불가 문장과 한계 문구만 보여 준다. 상대 진술·근거·책임 비율은 없다. */
export function CaseCompare({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const name = getFeatureName();
  const { data, error, loading, reload } = useGuardedLoad(params.caseId, dualApi.compare, d => (d.state === 'COMPARED' ? d : { ...d, comparison: null }),
    d => !['COMPARED', 'HELD', 'ENDED'].includes(d.state));
  const cmp = data?.state === 'COMPARED' ? data.comparison : null;
  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>{name} · 비교 결과</Text>
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error} />
      {cmp ? (
        <>
          <List id="agree" title="서로 같게 기억해요" items={cmp.agree} />
          <List id="differ" title="서로 다르게 기억해요" items={cmp.differ} />
          <List id="unknown" title="확인할 수 없어요" items={cmp.unknown} />
          <Text style={s.sub} testID="cmp-limits">{cmp.limits}</Text>
          <Text style={s.sub}>{COMPARE_DISCLAIMER}</Text>
        </>
      ) : null}
      {data?.state === 'HELD' ? <Card testID="cmp-held"><Text style={s.body}>{data.message ?? '이번에는 비교 결과를 드릴 수 없어요.'}</Text></Card> : null}
      {data?.state === 'ENDED' ? (
        <Card testID="cmp-ended">
          <Text style={s.h2}>{data.message ?? '비교할 수 없어요'}</Text>
          {data.notice ? <Text style={s.body}>{data.notice}</Text> : null}
        </Card>
      ) : null}
      {data && !['COMPARED', 'HELD', 'ENDED'].includes(data.state) ? (
        <Text style={s.body} testID="cmp-wait">아직 비교 중이에요. 잠시 뒤에 다시 확인해 주세요.</Text>
      ) : null}
      {data?.safety ? <SafetyView safety={data.safety} title="도움이 필요하다면" /> : null}
      <Button title="새로고침" kind="ghost" testID="cmp-reload" disabled={loading} onPress={reload} />
      <Button title="진행 상황으로" kind="ghost" testID="cmp-back" onPress={() => nav.pop()} />
    </ScrollView>
  );
}
