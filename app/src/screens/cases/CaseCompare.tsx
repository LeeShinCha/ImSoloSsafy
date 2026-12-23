import { Text, View } from 'react-native';

import { COMPARE_DISCLAIMER, dualApi } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { s } from '../../community/ui/kit';
import { getFeatureName } from './branding';
import { SafetyView } from './CaseSafety';
import { DualSteps, useGuardedLoad } from './dualShared';
import { Card, Dotted, ErrorText, Foot, Lead, Loading, Mark, Note, p, Page, Pill, TextLink } from './parts';

function List({ id, mark, title, items }: { id: string; mark: string; title: string; items: string[] }) {
  return (
    <Card testID={`cmp-${id}`}>
      <View style={s.row}>
        <Mark text={mark} />
        <Text style={[p.strong, p.fill]}>{title}</Text>
        <View><Pill label={`${items.length}개`} /></View>
      </View>
      {items.length === 0 ? <Text style={p.small}>해당하는 내용이 없어요.</Text> : items.map((t, i) => <Dotted key={i} testID={`cmp-${id}-${i}`}>{t}</Dotted>)}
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
    <Page>
      <DualSteps state={data?.state} />
      <Lead eyebrow={name} title={!data || cmp ? '두 사람의 기억을 나란히 놓았어요' : undefined} />
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error} onRetry={data ? undefined : reload} />
      {cmp ? (
        <>
          <List id="agree" mark="=" title="서로 같게 기억해요" items={cmp.agree} />
          <List id="differ" mark="≠" title="서로 다르게 기억해요" items={cmp.differ} />
          <List id="unknown" mark="?" title="확인할 수 없어요" items={cmp.unknown} />
          <Note>
            <Text style={p.small} testID="cmp-limits">{cmp.limits}</Text>
            <Text style={p.small}>{COMPARE_DISCLAIMER}</Text>
          </Note>
        </>
      ) : null}
      {data?.state === 'HELD' ? <Note testID="cmp-held"><Text style={p.strong}>{data.message ?? '이번에는 비교 결과를 드릴 수 없어요.'}</Text></Note> : null}
      {data?.state === 'ENDED' ? (
        <Note testID="cmp-ended">
          <Text style={p.strong}>{data.message ?? '비교할 수 없어요'}</Text>
          {data.notice ? <Text style={s.body}>{data.notice}</Text> : null}
        </Note>
      ) : null}
      {data && !['COMPARED', 'HELD', 'ENDED'].includes(data.state) ? (
        <Note><Text style={[p.strong, p.center]} testID="cmp-wait">아직 비교 중이에요. 잠시 뒤에 다시 확인해 주세요.</Text></Note>
      ) : null}
      {data?.safety ? <SafetyView safety={data.safety} title="도움이 필요하다면" /> : null}
      <Foot>
        {data ? <TextLink label="새로고침" testID="cmp-reload" disabled={loading} onPress={reload} /> : null}
        <TextLink label="진행 상황으로" tone="plain" testID="cmp-back" onPress={() => nav.pop()} />
      </Foot>
    </Page>
  );
}
