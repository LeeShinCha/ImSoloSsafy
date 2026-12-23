import { useCallback, useState } from 'react';
import { ActivityIndicator, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { casesApi, Coaching, Plan } from '../../api/cases';
import { color, s } from '../../community/ui/kit';
import { usePolling } from '../../community/ui/poll';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { useSafetyExit } from './CaseSafety';
import { Button, Card, ErrorText, Foot, Lead, Loading, Meter, Note, OptionRow, p, Page, Pill, TextLink } from './parts';

const STATUS_TEXT: Record<string, string> = {
  PENDING: '코칭 과제를 만들고 있어요. 잠시 뒤에 자동으로 나타나요.',
  NONE_APPROVED: '지금은 보여 드릴 수 있는 코칭 과제가 없어요.',
  FAILED: '코칭 과제를 만들지 못했어요. 나중에 다시 확인해 주세요.',
  NOT_APPLICABLE: '이 사연에는 코칭이 없어요.',
};

export function CaseCoaching({ params }: { params: { caseId: number } }) {
  const id = params.caseId;
  const [err, setErr] = useState<string | null>(null);
  // 안전 때문에 막힌 사연이면 코칭·체크리스트를 모두 비우고(null) 안내 화면으로 간다
  const exit = useSafetyExit(id);
  const fetchCoaching = useCallback(async () => {
    try {
      return await casesApi.coaching(id);
    } catch (e) {
      if (exit(e)) return null;
      throw e;
    }
  }, [id, exit]);
  const { data, setData, error, loading, reload } = useLoad<Coaching | null>(fetchCoaching, [fetchCoaching]);

  const { timedOut, restart } = usePolling(
    useCallback(async () => setData(await fetchCoaching()), [fetchCoaching, setData]),
    data?.coaching_status.status === 'PENDING',
  );

  const toggle = async (plan: Plan, idx: number, done: boolean) => {
    try {
      const next = await casesApi.check(plan.id, idx, done); // 토글이 아니라 true/false 를 명시해서 보낸다
      setData(d => d && { ...d, plans: d.plans.map(x => (x.id === next.id ? next : x)) });
      setErr(null);
    } catch (e) {
      if (exit(e)) setData(null);
      else if (e instanceof ApiError && e.status === 404) {
        // 과제가 없어졌다. 안전 전환 때 서버가 과제를 지우므로 옛 코칭을 바로 비우고 한 번만 다시 읽는다 (전환됐다면 그 응답이 안내 화면으로 보낸다)
        setData(null);
        setErr(null);
        reload();
      } else setErr(errMsg(e));
    }
  };

  return (
    <Page>
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error ?? err} onRetry={error && !data ? reload : undefined} />
      {data ? <Lead title="작은 것부터 하나씩 해 봐요" text={data.note} /> : null}
      {data && data.plans.length === 0 ? (
        <Note>
          {data.coaching_status.status === 'PENDING' ? <ActivityIndicator aria-hidden color={color.primary} /> : null}
          <Text style={[s.body, p.center]} testID="coaching-status">{STATUS_TEXT[data.coaching_status.status] ?? '준비된 과제가 없어요.'}</Text>
        </Note>
      ) : null}
      {data?.plans.map(plan => {
        const done = plan.steps.filter(st => st.done).length;
        const stateText = plan.status === 'DONE' ? '모두 해냈어요' : plan.status === 'DROPPED' ? '그만둔 과제' : '진행 중';
        return (
          <Card key={plan.id} testID={`plan-${plan.id}`}>
            <Text style={p.strong}>{plan.label}</Text>
            {plan.note ? <Text style={s.body}>{plan.note}</Text> : null}
            <View style={s.wrap}>
              <Pill label={stateText} tone={plan.status === 'DONE' ? 'main' : 'plain'} />
              <Text style={p.small}>{plan.steps.length}개 중 {done}개 했어요</Text>
            </View>
            <Meter percent={plan.steps.length ? (done / plan.steps.length) * 100 : 0} />
            <View style={p.gap10}>
              {plan.steps.map(st => (
                <OptionRow key={st.idx} role="checkbox" label={st.text} selected={st.done} testID={`check-${plan.id}-${st.idx}`}
                  onPress={() => toggle(plan, st.idx, !st.done)} />
              ))}
            </View>
          </Card>
        );
      })}
      {timedOut ? <Button title="다시 확인" testID="coaching-recheck" onPress={() => { restart(); reload(); }} /> : null}
      <Foot><TextLink label="새로고침" testID="coaching-reload" onPress={reload} /></Foot>
    </Page>
  );
}
