import { useEffect, useState } from 'react';
import { Alert, ScrollView, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { Analysis, CaseResult as Result, casesApi, CoachingStatus, Ground, isSafetyBlock, Verdict } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Disclaimer, Bar } from '../../community/ui/Disclaimer';
import { Button, Card, Chip, ErrorText, Loading, s, color } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';
import { SafetyView } from './CaseSafety';
import { AREA_LABEL, AREA_ORDER, isLegacyRubric, personaLabel, responsibilityText, SELF_SCORE_TITLE, selfScoreText } from './labels';

const BASIS: Record<string, string> = { STATED: '진술', INFERRED: '추정' };

export function BasisBadge({ basis }: { basis: string }) {
  const stated = basis === 'STATED';
  return (
    <Text testID={`badge-${basis}`} accessibilityLabel={stated ? '직접 쓴 내용에 근거' : 'AI가 추정한 내용'}
      style={{ fontSize: 12, fontWeight: '700', color: stated ? color.primary : color.warn }}>
      {BASIS[basis] ?? basis}
    </Text>
  );
}

function GroundItem({ g }: { g: Ground }) {
  return (
    <View style={{ gap: 4 }}>
      <View style={s.row}>
        <BasisBadge basis={g.basis} />
        <Text style={[s.body, { flex: 1 }]}>{g.text}</Text>
      </View>
      {g.quote ? <Text style={[s.sub, { fontStyle: 'italic' }]}>“{g.quote}”</Text> : null}
    </View>
  );
}

function PersonaTabs({ analyses }: { analyses: Analysis[] }) {
  const [idx, setIdx] = useState(0);
  const a = analyses[Math.min(idx, analyses.length - 1)];
  if (!a) return null;
  return (
    <View style={{ gap: 8 }}>
      <View style={s.wrap}>
        {analyses.map((p, i) => (
          <Chip key={p.persona_code} label={personaLabel(p.persona_code, p.display_name)} selected={i === idx} testID={`tab-${p.persona_code}`} onPress={() => setIdx(i)} />
        ))}
      </View>
      <Card testID="persona-body">
        <Text style={s.h2}>{a.body.headline}</Text>
        {a.body.points.map((pt, i) => (
          <View key={i} style={{ gap: 2 }}>
            <View style={s.row}>
              <BasisBadge basis={pt.basis} />
              <Text style={[s.body, { flex: 1 }]}>{pt.claim}</Text>
            </View>
            {pt.evidence ? <Text style={[s.sub, { fontStyle: 'italic' }]}>“{pt.evidence}”</Text> : null}
          </View>
        ))}
        <Text style={s.body}>{a.body.advice}</Text>
        <Text style={s.sub}>{a.body.limits}</Text>
      </Card>
    </View>
  );
}

const COACH_TEXT: Record<string, string> = {
  PENDING: '코칭 과제를 만들고 있어요.',
  READY: '나를 돌아보는 코칭 과제가 준비됐어요.',
  NONE_APPROVED: '지금은 보여 드릴 수 있는 코칭 과제가 없어요.',
  FAILED: '코칭 과제를 만들지 못했어요.',
};

/** r1 결과: 책임 비율 문구와 '내 행동 돌아보기' (행동 근거를 점수 옆에 보여 준다). 개인 점수는 본인 결과에서만 온다. */
function ScoredR1({ v }: { v: Verdict }) {
  const a = v.responsibility_a!;
  const b = v.responsibility_b!;
  const stated = v.grounds.filter(g => g.basis === 'STATED');
  const behavior = v.areas.find(x => x.area === 'ACTUAL_BEHAVIOR' && x.assessable);
  const behaviorGrounds = (behavior ? behavior.ground_idx.map(i => v.grounds[i]).filter((g): g is Ground => !!g && g.basis === 'STATED') : []);
  const shown = behaviorGrounds.length > 0 ? behaviorGrounds : stated;
  const assessed = AREA_ORDER.filter(code => v.areas.some(x => x.area === code && x.assessable));
  return (
    <>
      <Card testID="responsibility">
        <Text style={s.h2}>책임 비중</Text>
        <Text style={s.body} testID="responsibility-text">{responsibilityText(a, b)}</Text>
        <Bar a={a} label={`A ${a}퍼센트, B ${b}퍼센트`} />
        <View style={[s.row, { justifyContent: 'space-between' }]}>
          <Text style={s.body}>A(나) {a}%</Text>
          <Text style={s.body}>B(상대) {b}%</Text>
        </View>
        <Text style={s.sub}>작성자의 진술을 전제로 한 참고 값이에요.</Text>
      </Card>
      {v.trash_a != null ? (
        <Card testID="self-score">
          <Text style={s.h2}>{SELF_SCORE_TITLE}</Text>
          <Text style={s.body} testID="trash-a">{v.trash_a}점</Text>
          <Text style={s.body} testID="self-score-text">{selfScoreText(v.trash_a)}</Text>
          <Text style={s.sub}>책임 비중과 따로 계산한, 나의 행동만 돌아보는 참고 값이에요. 상대와 비교하지 않아요.</Text>
          {shown.length > 0 ? (
            <View style={{ gap: 6 }} testID="self-score-grounds">
              <Text style={s.sub}>돌아볼 행동의 바탕이 된 진술</Text>
              {shown.map((g, i) => <GroundItem key={i} g={g} />)}
            </View>
          ) : null}
        </Card>
      ) : null}
      {assessed.length > 0 ? (
        <Card testID="areas">
          <Text style={s.h2}>살펴본 영역</Text>
          <Text style={s.body}>{assessed.map(c => AREA_LABEL[c]).join(' · ')}</Text>
        </Card>
      ) : null}
    </>
  );
}

export function ResultView({ r, onCoaching, onPublish }: { r: Result; onCoaching?: () => void; onPublish?: () => void }) {
  const v = r.verdict;
  const legacy = isLegacyRubric((v as (Verdict & { rubric_version?: string | null }) | null | undefined)?.rubric_version);
  const scored = v?.result === 'SCORED' && v.responsibility_a != null && v.responsibility_b != null;
  const cs: CoachingStatus | null | undefined = r.coaching_status;
  return (
    <View style={{ gap: 12 }}>
      {r.status === 'DEFERRED' || (v && v.result === 'DEFERRED') ? (
        <Card testID="deferred">
          <Text style={s.h2}>판단을 보류했어요</Text>
          <Text style={s.body}>
            쓰신 내용만으로는 책임 비율을 말하기 어려웠어요. 점수는 보여 드리지 않고, 관점별 정리만 참고해 주세요.
          </Text>
        </Card>
      ) : null}
      {scored && v && !legacy ? <ScoredR1 v={v} /> : null}
      {scored && v && legacy ? (
        <Card testID="responsibility">
          <Text style={s.h2}>책임 비율</Text>
          <Bar a={v.responsibility_a!} label={`A ${v.responsibility_a}퍼센트, B ${v.responsibility_b}퍼센트`} />
          <View style={[s.row, { justifyContent: 'space-between' }]}>
            <Text style={s.body}>A(나) {v.responsibility_a}%</Text>
            <Text style={s.body}>B(상대) {v.responsibility_b}%</Text>
          </View>
          {v.trash_a != null ? (
            <Text style={s.body} testID="trash-a">내 지수: {v.trash_a}점 (나의 행동만 돌아보는 참고 값이에요)</Text>
          ) : null}
        </Card>
      ) : null}
      {r.breakup_advice ? (
        <Card testID="breakup-advice">
          <Text style={s.h2}>{r.breakup_advice.display_name}의 한마디</Text>
          <Text style={s.body} testID="breakup-advice-text">{r.breakup_advice.message}</Text>
        </Card>
      ) : null}
      {r.analyses && r.analyses.length > 0 ? <PersonaTabs analyses={r.analyses} /> : null}
      {v && v.grounds.length > 0 ? (
        <Card testID="grounds">
          <Text style={s.h2}>근거</Text>
          {v.grounds.map((g, i) => <GroundItem key={i} g={g} />)}
        </Card>
      ) : null}
      {v ? (
        <Card testID="limits">
          <Text style={s.h2}>한계</Text>
          <Text style={s.body}>{v.limits}</Text>
        </Card>
      ) : null}
      {cs && cs.status !== 'NOT_APPLICABLE' ? (
        <Card testID="coaching-card">
          <Text style={s.body}>{COACH_TEXT[cs.status] ?? '코칭 상태를 확인하고 있어요.'}</Text>
          {onCoaching ? <Button title="코칭 보기" kind="ghost" testID="go-coaching" onPress={onCoaching} /> : null}
        </Card>
      ) : null}
      {onPublish ? <Button title="이 사연 공개해서 투표 받기" kind="ghost" testID="go-publish" onPress={onPublish} /> : null}
    </View>
  );
}

export function CaseResult({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const id = params.caseId;
  const [r, setR] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    casesApi
      .result(id)
      .then(x => alive && (x.status === 'SAFETY_REDIRECT' ? nav.replace('CaseSafety', { caseId: id, safety: x.safety }) : setR(x)))
      .catch(e => {
        if (!alive) return;
        if (e instanceof ApiError && (e.code === 'CASE_NOT_READY' || isSafetyBlock(e.code))) {
          nav.replace('CaseQuestions', { caseId: id }); // 아직 처리 중이거나 실패(안전 확인 불확실 포함): 진행 화면에서 기다리거나 안내를 보고 다시 시도
        } else {
          setError(errMsg(e));
        }
      })
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, [id, nav]);

  const remove = () =>
    Alert.alert('사연 삭제', '삭제하면 되돌릴 수 없어요.', [
      { text: '취소', style: 'cancel' },
      { text: '삭제', style: 'destructive', onPress: () => casesApi.remove(id).then(() => nav.pop()).catch(e => setError(errMsg(e))) },
    ]);

  return (
    <ScrollView contentContainerStyle={s.pad}>
      <Text style={s.h1}>분석 결과</Text>
      {loading ? <Loading /> : null}
      <ErrorText message={error} />
      {r?.safety ? <SafetyView safety={r.safety} /> : null}
      {r && !r.safety ? (
        <ResultView r={r} onCoaching={() => nav.push('CaseCoaching', { caseId: id })} onPublish={() => nav.push('CasePublish', { caseId: id })} />
      ) : null}
      {/* 안내 문구는 어떤 상태에서도 항상 보인다 */}
      <Disclaimer text={r?.disclaimer} />
      {r ? <Button title="사연 삭제" kind="ghost" testID="case-delete" onPress={remove} /> : null}
    </ScrollView>
  );
}
