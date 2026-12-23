import { useEffect, useState } from 'react';
import { Alert, Pressable, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { Analysis, CaseResult as Result, casesApi, CoachingStatus, Ground, isSafetyBlock, Verdict } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { Disclaimer, Bar } from '../../community/ui/Disclaimer';
import { color, s } from '../../community/ui/kit';
import { errMsg } from '../../community/ui/useLoad';
import { SafetyView } from './CaseSafety';
import { AREA_LABEL, AREA_ORDER, isLegacyRubric, PERSONA_ROLE, personaLabel, responsibilityText, SELF_SCORE_TITLE, selfScoreText } from './labels';
import { Button, Card, ErrorText, feel, Foot, Loading, Mark, Meter, Note, p, Page, Pill, Quote, spaceKey, Split, TextLink, Tile } from './parts';
import { hasPeople, PeopleShare } from './people';

const BASIS: Record<string, string> = { STATED: '진술', INFERRED: '추정' };

export function BasisBadge({ basis }: { basis: string }) {
  const stated = basis === 'STATED';
  return (
    <Pill label={BASIS[basis] ?? basis} tone={stated ? 'main' : 'plain'} dashed={!stated} testID={`badge-${basis}`}
      accessibilityLabel={stated ? '직접 쓴 내용에 근거' : 'AI가 추정한 내용'} />
  );
}

/** 배지 + 문장 + 인용. */
function Claim({ basis, text, quote }: { basis: string; text: string; quote?: string | null }) {
  return (
    <View style={p.gap6}>
      <View style={r.claim}>
        <BasisBadge basis={basis} />
        <Text style={[s.body, p.fill]}>{text}</Text>
      </View>
      {quote ? <Quote>“{quote}”</Quote> : null}
    </View>
  );
}

function PersonaTab({ label, testID, a, selected, onPress }: { label: string; testID: string; a: Analysis; selected: boolean; onPress: () => void }) {
  const role = PERSONA_ROLE[a.persona_code];
  return (
    <Pressable accessibilityRole="tab" aria-selected={selected} accessibilityLabel={label} testID={testID} onPress={onPress} {...spaceKey(onPress)}
      style={feel([r.tab, selected && r.tabOn])}>
      <Mark text={(role ?? a.display_name).slice(0, 1)} on={selected} />
      <View style={p.fill}>
        <Text style={r.tabName}>{a.display_name}</Text>
        {role ? <Text style={r.tabRole}>{role}</Text> : null}
      </View>
    </Pressable>
  );
}

function PersonaTabs({ analyses }: { analyses: Analysis[] }) {
  const [idx, setIdx] = useState(0);
  const a = analyses[Math.min(idx, analyses.length - 1)];
  if (!a) return null;
  return (
    <View style={p.gap10}>
      <Text accessibilityRole="header" style={p.sectionTitle}>네 관점의 이야기</Text>
      <View accessibilityRole="tablist" style={r.tabs}>
        {analyses.map((x, i) => (
          <PersonaTab key={x.persona_code} label={personaLabel(x.persona_code, x.display_name)} testID={`tab-${x.persona_code}`} a={x}
            selected={i === idx} onPress={() => setIdx(i)} />
        ))}
      </View>
      <View testID="persona-body" style={r.bubble}>
        <Text style={r.headline}>{a.body.headline}</Text>
        {a.body.points.map((pt, i) => <Claim key={i} basis={pt.basis} text={pt.claim} quote={pt.evidence} />)}
        {a.body.advice ? (
          <View style={p.gap4}>
            <Text style={r.label}>이렇게 해 보세요</Text>
            <Text style={s.body}>{a.body.advice}</Text>
          </View>
        ) : null}
        {a.body.limits ? <Text style={p.small}>{a.body.limits}</Text> : null}
      </View>
    </View>
  );
}

const COACH_TEXT: Record<string, string> = {
  PENDING: '코칭 과제를 만들고 있어요.',
  READY: '나를 돌아보는 코칭 과제가 준비됐어요.',
  NONE_APPROVED: '지금은 보여 드릴 수 있는 코칭 과제가 없어요.',
  FAILED: '코칭 과제를 만들지 못했어요.',
};

function Share({ who, percent, tint, end }: { who: string; percent: number; tint: string; end?: boolean }) {
  return (
    <View style={end ? r.shareEnd : null}>
      <View style={s.row}>
        <View style={[r.dot, { backgroundColor: tint }]} />
        <Text style={p.small}>{who}</Text>
      </View>
      <Text style={r.number}>{percent}%</Text>
    </View>
  );
}

const SHARE_NOTE = '작성자의 진술을 전제로 한 참고 값이에요.';
const LEGACY_SELF_NOTE = '나의 행동만 돌아보는 참고 값이에요';
const SELF_NOTE = '책임 비중과 따로 계산한, 나의 행동만 돌아보는 참고 값이에요. 상대와 비교하지 않아요.';

/** r1 결과: 책임 비율 문구와 '내 행동 돌아보기' (행동 근거를 점수 옆에 보여 준다). 개인 점수는 본인 결과에서만 온다.
 *  judgesAbove: 점수가 화면 위(웹의 판정단)에 이미 크게 나올 때. 숫자를 되풀이하지 않고 읽는 법과 바탕 진술만 남긴다.
 *  세 사람 이상 사연은 위에 나오지 않는 제3자 몫이 있으므로 어느 쪽에서든 사람별 비중을 모두 보여 준다. */
function ScoredR1({ v, judgesAbove }: { v: Verdict; judgesAbove: boolean }) {
  const a = v.responsibility_a!;
  const b = v.responsibility_b!;
  const people = hasPeople(v);
  // 서버가 고른 작성자 본인의 행동 근거만 보인다. 영역 근거에는 상대의 행동이 섞이므로 대신 쓰지 않는다 (없으면 묶음을 숨긴다)
  const shown = (v.self_ground_idx ?? []).map(i => v.grounds[i]).filter((g): g is Ground => !!g && g.basis === 'STATED');
  const self = v.trash_a != null ? (
    <>
      <Text style={judgesAbove ? s.body : p.strong} testID="self-score-text">{selfScoreText(v.trash_a)}</Text>
      <Text style={p.small}>{SELF_NOTE}</Text>
      {shown.length > 0 ? (
        <View style={r.block} testID="self-score-grounds">
          <Text style={r.label}>돌아볼 행동의 바탕이 된 진술</Text>
          {shown.map((g, i) => <Claim key={i} basis={g.basis} text={g.text} quote={g.quote} />)}
        </View>
      ) : null}
    </>
  ) : null;
  if (judgesAbove && self) { // 판정단은 개인 점수가 있을 때만 점수를 보여 준다
    return (
      <Card testID="score-guide">
        <Text style={p.strong}>점수는 이렇게 읽어 주세요</Text>
        {people ? <PeopleShare v={v} /> : (
          <>
            <Text style={s.body} testID="responsibility-text">{responsibilityText(a, b)}</Text>
            <Text style={p.small}>{SHARE_NOTE}</Text>
          </>
        )}
        {people ? <Text style={[r.label, r.apart]}>{SELF_SCORE_TITLE}</Text> : null}
        {self}
      </Card>
    );
  }
  return (
    <>
      {people ? <View testID="responsibility" style={p.hero}><PeopleShare v={v} /></View> : (
        <View testID="responsibility" style={p.hero}>
          <Text style={r.label}>책임 비중</Text>
          <Text style={r.verdict} testID="responsibility-text">{responsibilityText(a, b)}</Text>
          <View style={p.gap6}>
            <View style={r.shares}>
              <Share who="나(A)" percent={a} tint={color.love} />
              <Share who="상대(B)" percent={b} tint={color.leaf} end />
            </View>
            <Bar a={a} label={`A ${a}퍼센트, B ${b}퍼센트`} />
          </View>
          <Text style={p.small}>{SHARE_NOTE}</Text>
        </View>
      )}
      {v.trash_a != null ? (
        <Card testID="self-score">
          <Text style={r.label}>{SELF_SCORE_TITLE}</Text>
          <Text style={r.number} testID="trash-a">{v.trash_a}점</Text>
          <Meter percent={v.trash_a} />
          {self}
        </Card>
      ) : null}
    </>
  );
}

/** judgesAbove: 네 관점과 점수를 화면 위에서 이미 보여 줄 때 true (웹의 판정단 말풍선). 그 부분을 되풀이하지 않는다. */
export function ResultView({ r: res, onCoaching, onPublish, judgesAbove = false }: {
  r: Result; onCoaching?: () => void; onPublish?: () => void; judgesAbove?: boolean;
}) {
  const v = res.verdict;
  const legacy = isLegacyRubric((v as (Verdict & { rubric_version?: string | null }) | null | undefined)?.rubric_version);
  const scored = v?.result === 'SCORED' && v.responsibility_a != null && v.responsibility_b != null;
  const assessed = v && scored && !legacy ? AREA_ORDER.filter(code => v.areas.some(x => x.area === code && x.assessable)) : [];
  const cs: CoachingStatus | null | undefined = res.coaching_status;
  return (
    <View style={r.stack}>
      {res.status === 'DEFERRED' || (v && v.result === 'DEFERRED') ? (
        <Note testID="deferred">
          <Text style={p.strong}>판단을 보류했어요</Text>
          <Text style={s.body}>
            쓰신 내용만으로는 책임 비율을 말하기 어려웠어요. 점수는 보여 드리지 않고, 관점별 정리만 참고해 주세요.
          </Text>
        </Note>
      ) : null}
      {scored && v && !legacy ? <ScoredR1 v={v} judgesAbove={judgesAbove} /> : null}
      {scored && v && legacy && judgesAbove && v.trash_a != null ? ( // 판정단은 개인 점수가 있을 때만 두 숫자를 보여 준다
        <Card testID="score-guide">
          <Text style={p.strong}>점수는 이렇게 읽어 주세요</Text>
          <Text style={s.body}>{SELF_SCORE_TITLE} 점수는 {LEGACY_SELF_NOTE}.</Text>
        </Card>
      ) : scored && v && legacy ? (
        <View testID="responsibility" style={p.hero}>
          <Text style={r.label}>책임 비율</Text>
          <Bar a={v.responsibility_a!} label={`A ${v.responsibility_a}퍼센트, B ${v.responsibility_b}퍼센트`} />
          <View style={r.shares}>
            <Text style={p.strong}>A(나) {v.responsibility_a}%</Text>
            <Text style={p.strong}>B(상대) {v.responsibility_b}%</Text>
          </View>
          {v.trash_a != null ? (
            <Text style={s.body} testID="trash-a">내 지수: {v.trash_a}점 ({LEGACY_SELF_NOTE})</Text>
          ) : null}
        </View>
      ) : null}
      {res.breakup_advice ? (
        <Note testID="breakup-advice">
          <Text style={p.strong}>{res.breakup_advice.display_name}의 한마디</Text>
          <Text style={s.body} testID="breakup-advice-text">{res.breakup_advice.message}</Text>
        </Note>
      ) : null}
      {!judgesAbove && res.analyses && res.analyses.length > 0 ? <PersonaTabs analyses={res.analyses} /> : null}
      {v ? (
        <Card>
          <Text accessibilityRole="header" style={p.strong}>이렇게 봤어요</Text>
          {v.grounds.length > 0 ? (
            <View testID="grounds" style={r.block}>
              <Text style={r.label}>근거</Text>
              {v.grounds.map((g, i) => <Claim key={i} basis={g.basis} text={g.text} quote={g.quote} />)}
            </View>
          ) : null}
          {assessed.length > 0 ? (
            <View testID="areas" style={r.block}>
              <Text style={r.label}>살펴본 영역</Text>
              <View style={s.wrap}>{assessed.map(c => <Pill key={c} label={AREA_LABEL[c]} />)}</View>
            </View>
          ) : null}
          <View testID="limits" style={r.block}>
            <Text style={r.label}>한계</Text>
            <Text style={s.body}>{v.limits}</Text>
          </View>
        </Card>
      ) : null}
      {cs && cs.status !== 'NOT_APPLICABLE' ? (
        <Card testID="coaching-card">
          <Split action={onCoaching ? <Button title="코칭 보기" kind={cs.status === 'READY' ? 'primary' : 'ghost'} testID="go-coaching" onPress={onCoaching} /> : null}>
            <Text style={p.strong}>{COACH_TEXT[cs.status] ?? '코칭 상태를 확인하고 있어요.'}</Text>
            {/* 웹의 판정단 말풍선이 이 버튼을 '코칭 보기' 라는 이름으로 가리킨다 */}
          </Split>
        </Card>
      ) : null}
      {onPublish ? (
        <Tile title="이 사연 공개해서 투표 받기" text="운영팀 확인 뒤 이름을 뺀 요약이 공개돼요. 투표한 사람에게는 AI 책임 비율도 보여요" testID="go-publish" onPress={onPublish} />
      ) : null}
    </View>
  );
}

export function CaseResult({ params, judgesAbove }: { params: { caseId: number }; judgesAbove?: boolean }) {
  const nav = useNav();
  const id = params.caseId;
  const [res, setRes] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let alive = true;
    casesApi
      .result(id)
      .then(x => alive && (x.status === 'SAFETY_REDIRECT' ? nav.replace('CaseSafety', { caseId: id, safety: x.safety }) : setRes(x)))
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
  }, [id, nav, tries]);
  const again = () => { setError(null); setLoading(true); setTries(n => n + 1); };

  const remove = () =>
    Alert.alert('사연 삭제', '삭제하면 되돌릴 수 없어요.', [
      { text: '취소', style: 'cancel' },
      { text: '삭제', style: 'destructive', onPress: () => casesApi.remove(id).then(() => nav.pop()).catch(e => setError(errMsg(e))) },
    ]);

  return (
    <Page>
      {loading ? <Loading /> : null}
      <ErrorText message={error} onRetry={res ? undefined : again} />
      {res?.safety ? <SafetyView safety={res.safety} /> : null}
      {res && !res.safety ? (
        <ResultView r={res} judgesAbove={judgesAbove} onCoaching={() => nav.push('CaseCoaching', { caseId: id })} onPublish={() => nav.push('CasePublish', { caseId: id })} />
      ) : null}
      {/* 안내 문구는 어떤 상태에서도 항상 보인다 */}
      <Disclaimer text={res?.disclaimer} />
      <Foot danger={res ? <TextLink label="사연 삭제" tone="danger" testID="case-delete" onPress={remove} /> : null} />
    </Page>
  );
}

const r = StyleSheet.create({
  stack: { gap: 22 },
  label: { fontSize: 14, fontWeight: '700', color: color.sub, lineHeight: 20 },
  verdict: { fontSize: 20, fontWeight: '800', color: color.text, letterSpacing: -0.5, lineHeight: 29 },
  number: { fontSize: 34, fontWeight: '800', color: color.text, letterSpacing: -1, lineHeight: 42 },
  shares: { flexDirection: 'row', justifyContent: 'space-between', gap: 12 },
  shareEnd: { alignItems: 'flex-end' },
  dot: { width: 10, height: 10, borderRadius: 5 },
  claim: { flexDirection: 'row', alignItems: 'flex-start', gap: 8 },
  tabs: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  tab: { flexDirection: 'row', alignItems: 'center', gap: 10, flexGrow: 1, flexShrink: 1, flexBasis: 140, minWidth: 0, padding: 9, borderRadius: 14, borderWidth: 1.5, borderColor: color.wash, backgroundColor: color.wash },
  tabOn: { borderColor: color.love, backgroundColor: color.petalSoft },
  tabName: { fontSize: 14, fontWeight: '700', color: color.text, lineHeight: 19 },
  tabRole: { fontSize: 12, color: color.sub, lineHeight: 16 },
  bubble: { gap: 14, padding: 18, borderRadius: 20, borderTopLeftRadius: 5, backgroundColor: color.wash },
  headline: { fontSize: 18, fontWeight: '800', color: color.text, letterSpacing: -0.4, lineHeight: 27 },
  block: { gap: 10, paddingTop: 8 },
  apart: { paddingTop: 10 },
});
