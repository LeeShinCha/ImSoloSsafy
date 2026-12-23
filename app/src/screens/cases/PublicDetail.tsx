import { useState } from 'react';
import { Alert, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { useNav } from '../../community/Stack';
import { ReportModal } from '../../community/ui/ReportModal';
import { useLock } from '../../community/ui/useLock';

import { AiResult, PublicDetail as Detail, publicApi, VoteResult, voteResultView } from '../../api/cases';
import { Bar, Disclaimer } from '../../community/ui/Disclaimer';
import { Button, Card, color, ErrorText, Loading, s } from '../../community/ui/kit';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { VOTE_LABEL } from './labels';
import { Meter, OptionRow, p, Page, Pill, TextLink, wash } from './parts';
import { PublicShare } from './people';

export function VoteResultView({ result, labels, mine }: { result: VoteResult; labels: Record<string, string>; mine?: string | null }) {
  const v = voteResultView(result);
  if (v.hidden) {
    return <Text testID="vote-hidden" style={s.body}>{v.text}</Text>;
  }
  return (
    <View testID="vote-bars" style={d.bars}>
      {v.bars.map(b => (
        <View key={b.choice} style={p.gap4}>
          <View style={s.wrap}>
            <Text style={b.choice === mine ? p.strong : s.body}>{labels[b.choice] ?? b.choice} {b.percent}%</Text>
            {b.choice === mine ? <Pill label="내 선택" tone="main" /> : null}
          </View>
          <Meter percent={b.percent} />
        </View>
      ))}
      <Text style={p.small}>{v.note}</Text>
    </View>
  );
}

export function AiResultView({ ai, disclaimer }: { ai: AiResult; disclaimer: string }) {
  const scored = ai.result === 'SCORED' && ai.responsibility_a != null && ai.responsibility_b != null;
  const others = ai.responsibility_others ?? 0; // 세 사람 이상 사연: A 와 B 만으로는 100 이 되지 않는다
  return (
    <Card testID="ai-result">
      <Text style={p.strong}>AI 의견</Text>
      {scored && others > 0 ? <PublicShare a={ai.responsibility_a!} b={ai.responsibility_b!} others={others} /> : scored ? (
        <>
          <Bar a={ai.responsibility_a!} label={`책임 비율 A ${ai.responsibility_a}퍼센트, B ${ai.responsibility_b}퍼센트`} />
          <Text style={s.body}>책임 비율 A {ai.responsibility_a}% · B {ai.responsibility_b}%</Text>
        </>
      ) : (
        <Text style={s.body}>AI는 이 사연에 대해 판단을 보류했어요.</Text>
      )}
      <Text style={p.small}>{ai.limits}</Text>
      <Text style={p.small}>{ai.note}</Text>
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
  const mineInBars = !!data?.result.visible && data.result.options.some(o => o.choice === data.my_vote);
  return (
    <Page>
      {loading && !data ? <Loading /> : null}
      <ErrorText message={error ?? err} />
      {data ? (
        <>
          <View style={d.story}><Text style={d.summary} testID="pub-summary">{data.summary}</Text></View>
          {data.can_vote ? (
            <Card testID="vote-box">
              <Text style={p.strong}>누가 더 책임이 있다고 생각해요?</Text>
              <View accessibilityRole="radiogroup" style={p.gap8}>
                {data.vote_options.map(o => (
                  <OptionRow key={o.choice} role="radio" label={o.label} selected={choice === o.choice} testID={`vote-${o.choice}`} onPress={() => setChoice(o.choice)} />
                ))}
              </View>
              <Button title="투표하기" disabled={!choice || busy} testID="vote-submit" onPress={vote} />
              <Text style={[p.small, p.center]}>투표하면 AI 의견을 볼 수 있어요.</Text>
            </Card>
          ) : null}
          <Card>
            <Text style={p.strong}>투표 결과</Text>
            {data.is_mine ? <Text style={p.small}>내 사연에는 투표할 수 없어요.</Text> : null}
            {data.closed && !data.my_vote ? <Text style={p.small}>투표가 마감됐어요.</Text> : null}
            {data.my_vote && !mineInBars ? <Text style={p.small}>내 선택: {VOTE_LABEL[data.my_vote] ?? labels[data.my_vote]}</Text> : null}
            <VoteResultView result={data.result} labels={labels} mine={data.my_vote} />
          </Card>
          {data.ai_result ? <AiResultView ai={data.ai_result} disclaimer={data.disclaimer} /> : <Disclaimer text={data.disclaimer} />}
          {!data.is_mine ? <TextLink label="신고하기" tone="plain" testID="pub-report" onPress={() => setReporting(true)} /> : null}
        </>
      ) : null}
      <ReportModal visible={reporting} onPick={report} onClose={() => setReporting(false)} />
    </Page>
  );
}

const d = StyleSheet.create({
  story: { padding: 18, borderRadius: 16, borderWidth: 1, borderColor: color.line, backgroundColor: wash },
  summary: { fontSize: 16, color: color.text, lineHeight: 25 },
  bars: { gap: 12, paddingTop: 4 },
});
