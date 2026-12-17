import { useCallback, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { casesApi, Coaching, Plan } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Button, Card, Chip, ErrorText, Loading, s } from '../../community/ui/kit';
import { usePolling } from '../../community/ui/poll';
import { errMsg, useLoad } from '../../community/ui/useLoad';

const STATUS_TEXT: Record<string, string> = {
  PENDING: '코칭 과제를 만들고 있어요. 잠시 뒤에 자동으로 나타나요.',
  NONE_APPROVED: '지금은 보여 드릴 수 있는 코칭 과제가 없어요.',
  FAILED: '코칭 과제를 만들지 못했어요. 나중에 다시 확인해 주세요.',
  NOT_APPLICABLE: '이 사연에는 코칭이 없어요.',
};

export function CaseCoaching({ params }: { params: { caseId: number } }) {
  const id = params.caseId;
  const nav = useNav();
  const [err, setErr] = useState<string | null>(null);
  // 안전 전환된 사연이면 코칭·체크리스트를 모두 비우고 안전 화면으로 간다
  const fetchCoaching = useCallback(async () => {
    try {
      return await casesApi.coaching(id);
    } catch (e) {
      if (e instanceof ApiError && e.code === 'CASE_SAFETY_LOCKED') {
        nav.replace('CaseSafety', { caseId: id });
      }
      throw e;
    }
  }, [id, nav]);
  const { data, setData, error, loading, reload } = useLoad<Coaching>(fetchCoaching, [fetchCoaching]);

  const { timedOut, restart } = usePolling(
    useCallback(async () => setData(await fetchCoaching()), [fetchCoaching, setData]),
    data?.coaching_status.status === 'PENDING',
  );

  const toggle = async (plan: Plan, idx: number, done: boolean) => {
    try {
      const next = await casesApi.check(plan.id, idx, done); // 토글이 아니라 true/false 를 명시해서 보낸다
      setData(d => d && { ...d, plans: d.plans.map(p => (p.id === next.id ? next : p)) });
      setErr(null);
    } catch (e) {
      if (e instanceof ApiError && e.code === 'CASE_SAFETY_LOCKED') {
        setData(null);
        nav.replace('CaseSafety', { caseId: id });
        return;
      }
      setErr(errMsg(e));
    }
  };

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>코칭</Text>
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error ?? err} />
      {data ? <Text style={s.sub}>{data.note}</Text> : null}
      {data && data.plans.length === 0 ? (
        <Text style={s.body} testID="coaching-status">{STATUS_TEXT[data.coaching_status.status] ?? '준비된 과제가 없어요.'}</Text>
      ) : null}
      {data?.plans.map(p => (
        <Card key={p.id} testID={`plan-${p.id}`}>
          <Text style={s.h2}>{p.label}</Text>
          <Text style={s.sub}>{p.status === 'DONE' ? '모두 해냈어요' : p.status === 'DROPPED' ? '그만둔 과제' : '진행 중'}</Text>
          {p.note ? <Text style={s.body}>{p.note}</Text> : null}
          {p.steps.map(st => (
            <View key={st.idx} style={[s.row, { justifyContent: 'space-between' }]}>
              <Text style={[s.body, { flex: 1 }]}>{st.text}</Text>
              <Chip label={st.done ? '했어요' : '아직'} selected={st.done} testID={`check-${p.id}-${st.idx}`}
                onPress={() => toggle(p, st.idx, !st.done)} />
            </View>
          ))}
        </Card>
      ))}
      {timedOut ? <Button title="다시 확인" testID="coaching-recheck" onPress={() => { restart(); reload(); }} /> : null}
      <Button title="새로고침" kind="ghost" testID="coaching-reload" onPress={reload} />
    </ScrollView>
  );
}
