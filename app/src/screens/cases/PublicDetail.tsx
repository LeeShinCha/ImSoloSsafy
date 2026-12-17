import { useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { useNav } from '../../community/Stack';
import { ReportModal } from '../../community/ui/ReportModal';
import { useLock } from '../../community/ui/useLock';

import { AiResult, PublicDetail as Detail, publicApi, VoteResult, voteResultView } from '../../api/cases';
import { Bar, Disclaimer } from '../../community/ui/Disclaimer';
import { Button, Card, Chip, ErrorText, Loading, s } from '../../community/ui/kit';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { VOTE_LABEL } from './labels';

export function VoteResultView({ result, labels }: { result: VoteResult; labels: Record<string, string> }) {
  const v = voteResultView(result);
  if (v.hidden) {
    return <Text testID="vote-hidden" style={s.body}>{v.text}</Text>;
  }
  return (
    <View testID="vote-bars" style={{ gap: 8 }}>
      {v.bars.map(b => (
        <View key={b.choice} style={{ gap: 2 }}>
          <Text style={s.body}>{labels[b.choice] ?? b.choice} {b.percent}%</Text>
          <View style={{ height: 10, borderRadius: 5, backgroundColor: '#E5E7EB', overflow: 'hidden' }}>
            <View style={{ width: `${b.percent}%`, flex: 0, height: 10, backgroundColor: '#3B5BDB' }} />
          </View>
        </View>
      ))}
      <Text style={s.sub}>{v.note}</Text>
    </View>
  );
}

export function AiResultView({ ai, disclaimer }: { ai: AiResult; disclaimer: string }) {
  const scored = ai.result === 'SCORED' && ai.responsibility_a != null && ai.responsibility_b != null;
  return (
    <Card testID="ai-result">
      <Text style={s.h2}>AI 의견</Text>
      {scored ? (
        <>
          <Bar a={ai.responsibility_a!} label={`책임 비율 A ${ai.responsibility_a}퍼센트, B ${ai.responsibility_b}퍼센트`} />
          <Text style={s.body}>책임 비율 A {ai.responsibility_a}% · B {ai.responsibility_b}%</Text>
        </>
      ) : (
        <Text style={s.body}>AI는 이 사연에 대해 판단을 보류했어요.</Text>
      )}
      <Text style={s.sub}>{ai.limits}</Text>
      <Text style={s.sub}>{ai.note}</Text>
      <Disclaimer text={ai.disclaimer || disclaimer} />
    </Card>
  );
}

export function PublicDetail({ params }: { params: { id: number } }) {
  const id = params.id;
  const nav = useNav();
  // 없어졌거나(404) 볼 수 없게 된 글은 요약을 지우고 목록으로 돌아간다
  const goneBack = (e: unknown) => {
    if (e instanceof ApiError && e.status === 404) {
      nav.pop();
      return true;
    }
    return false;
  };
  const { data, setData, error, loading } = useLoad<Detail>(async () => {
    try {
      return await publicApi.get(id);
    } catch (e) {
      goneBack(e);
      throw e;
    }
  }, [id]);
  const [choice, setChoice] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [reporting, setReporting] = useState(false);
  const { busy, run } = useLock();

  const vote = () => run(async () => {
    if (!choice) return;
    try {
      setData(await publicApi.vote(id, choice));
      setErr(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        setData(null);
        nav.pop();
        return;
      }
      setErr(errMsg(e));
    }
  });

  const report = (code: string) => {
    setReporting(false);
    publicApi.report(id, code)
      .then(() => Alert.alert('신고했어요', '처리 결과는 알림으로 알려 드려요.'))
      .catch(e => setErr(errMsg(e)));
  };

  const labels = Object.fromEntries((data?.vote_options ?? []).map(o => [o.choice, o.label]));
  return (
    <ScrollView contentContainerStyle={s.pad}>
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error ?? err} />
      {data ? (
        <>
          <Text style={s.body} testID="pub-summary">{data.summary}</Text>
          {data.my_vote ? <Text style={s.sub}>내 선택: {VOTE_LABEL[data.my_vote] ?? labels[data.my_vote]}</Text> : null}
          {data.can_vote ? (
            <Card testID="vote-box">
              <Text style={s.h2}>누가 더 책임이 있다고 생각해요?</Text>
              <View style={s.wrap}>
                {data.vote_options.map(o => (
                  <Chip key={o.choice} label={o.label} selected={choice === o.choice} testID={`vote-${o.choice}`} onPress={() => setChoice(o.choice)} />
                ))}
              </View>
              <Button title="투표하기" disabled={!choice || busy} testID="vote-submit" onPress={vote} />
              <Text style={s.sub}>투표하면 AI 의견을 볼 수 있어요.</Text>
            </Card>
          ) : null}
          {data.is_mine ? <Text style={s.sub}>내 사연에는 투표할 수 없어요.</Text> : null}
          {data.closed && !data.my_vote ? <Text style={s.sub}>투표가 마감됐어요.</Text> : null}
          <Card>
            <Text style={s.h2}>투표 결과</Text>
            <VoteResultView result={data.result} labels={labels} />
          </Card>
          {data.ai_result ? <AiResultView ai={data.ai_result} disclaimer={data.disclaimer} /> : <Disclaimer text={data.disclaimer} />}
          {!data.is_mine ? <Button title="신고하기" kind="ghost" testID="pub-report" onPress={() => setReporting(true)} /> : null}
        </>
      ) : null}
      <ReportModal visible={reporting} onPick={report} onClose={() => setReporting(false)} />
    </ScrollView>
  );
}
