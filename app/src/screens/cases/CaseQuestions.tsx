import { ComponentRef, useCallback, useRef, useState } from 'react';
import { ActivityIndicator, LayoutChangeEvent, ScrollView, StyleSheet, Text, View } from 'react-native';

import { ApiError } from '../../api/client';
import { casesApi, CaseStatus, LIMITS, Questions, isSafetyBlock } from '../../api/cases';
import { useNav } from '../../community/Stack';
import { color, Field, s } from '../../community/ui/kit';
import { shouldPoll, usePolling } from '../../community/ui/poll';
import { useLock } from '../../community/ui/useLock';
import { errMsg, useLoad } from '../../community/ui/useLoad';
import { SafetyUncertainView } from './CaseSafety';
import { STATUS_LABEL } from './labels';
import { Button, Card, ErrorText, Loading, Note, p, Page, Pill, Split, Steps, TextLink } from './parts';

const WAIT_TEXT: Partial<Record<CaseStatus, string>> = {
  RECEIVED: '사연을 정리하고 있어요…',
  QUESTIONING: 'AI가 다음 질문을 준비하고 있어요…',
  READY: '분석을 준비하고 있어요…',
  ANALYZING: '네 가지 관점으로 분석하고 있어요. 잠시만 기다려 주세요…',
};

const STEPS = ['사연 정리', '추가 질문', '네 관점 분석', '결과'];
const STEP_AT: Partial<Record<CaseStatus, number>> = { RECEIVED: 1, QUESTIONING: 2, READY: 3, ANALYZING: 3 };

/** 말풍선. now 는 지금 답할 질문. */
function Bubble({ mine, now, text, testID }: { mine?: boolean; now?: boolean; text: string; testID?: string }) {
  return (
    <View testID={testID} style={[b.bubble, mine ? b.mine : b.ask, now && b.now]}>
      <Text style={[s.body, mine && p.onPrimary, now && b.nowText]}>{text}</Text>
    </View>
  );
}

export function CaseQuestions({ params }: { params: { caseId: number } }) {
  const nav = useNav();
  const id = params.caseId;
  const [q, setQ] = useState<Questions | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState('');
  const { busy, run: lock } = useLock();
  const [note, setNote] = useState<string | null>(null);
  const scroller = useRef<ComponentRef<typeof ScrollView>>(null);
  const at = useRef<{ turns?: number; now?: number; seen?: number }>({});

  const route = useCallback(
    (status: CaseStatus, failure?: Questions['failure'], safetyCheck?: Questions['safety_check']) => {
      if (isSafetyBlock(failure?.code) || safetyCheck === 'RUNNING') {
        return; // 안전 확인을 못 마쳤거나 재검사 중인 사연은 (끝난 사연이라도) 결과로 보내지 않는다: 이 화면의 안내·대기에 머문다 (결과 화면과 오가지 않게)
      }
      if (status === 'COMPLETED' || status === 'DEFERRED') {
        nav.replace('CaseResult', { caseId: id });
      } else if (status === 'SAFETY_REDIRECT') {
        nav.replace('CaseSafety', { caseId: id });
      }
    },
    [nav, id],
  );

  const refresh = useCallback(async () => {
    const next = await casesApi.questions(id);
    setQ(next);
    setError(null);
    route(next.status, next.failure, next.safety_check);
  }, [id, route]);

  const { loading } = useLoad(async () => {
    try {
      await refresh();
    } catch (e) {
      setError(errMsg(e));
    }
    return null;
  }, [id]);

  // 서버가 일하는 동안만 묻는다. 상태가 바뀌어 shouldPoll 이 false 가 되면 멈춘다.
  const rechecking = q?.safety_check === 'RUNNING' && !isSafetyBlock(q.failure?.code);
  const waiting = !!q && (rechecking || shouldPoll(q.status, q.pending_seq));
  const { timedOut, restart } = usePolling(refresh, waiting, q?.turns.length);

  const run = (fn: () => Promise<unknown>) => lock(async () => {
    try {
      await fn();
      setError(null);
    } catch (e) {
      if (e instanceof ApiError && e.code === 'CASE_SAFETY_LOCKED') {
        setQ(null); // 낡은 질문·답은 지운다
        nav.replace('CaseSafety', { caseId: id });
        return;
      }
      if (e instanceof ApiError && e.code === 'CASE_QUESTION_ANSWERED') {
        await refresh().catch(() => {}); // 이미 답한 질문: 서버 상태를 다시 읽는다
      }
      setError(errMsg(e));
    }
  });

  const send = (unknown: boolean) =>
    run(async () => {
      if (q?.pending_seq == null) return;
      const seq = q.pending_seq;
      const r = await casesApi.answer(id, seq, text.trim() || null, unknown);
      if (r.status === 'SAFETY_REDIRECT') {
        nav.replace('CaseSafety', { caseId: id, safety: r.safety });
        return;
      }
      setNote(r.pii_masked?.length ? '이름·연락처처럼 보이는 부분은 가려서 전달했어요.' : null);
      setText('');
      await refresh();
    });

  if (!q) {
    return (
      <Page>
        {loading ? <Loading /> : null}
        <ErrorText message={error} onRetry={() => { refresh().catch(e => setError(errMsg(e))); }} retryID="q-reload" />
      </Page>
    );
  }

  if (isSafetyBlock(q.failure?.code)) {
    // 전용 화면 먼저: 이전 질문·답은 보여 주지 않는다. 재시도는 사용자가 누를 때만.
    return (
      <Page>
        <SafetyUncertainView message={q.failure.message} safety={q.safety} busy={busy} error={error}
          onRetry={() => run(async () => { await casesApi.retry(id); await refresh(); })} />
        <Text style={p.small}>{q.disclaimer}</Text>
      </Page>
    );
  }

  const pending = q.pending_seq != null ? q.turns.find(t => t.seq === q.pending_seq) : undefined;
  const asking = !!pending && q.status === 'QUESTIONING';
  // 앞의 문답이 쌓이면 지금 답할 질문이 화면 아래로 밀려난다: 새 질문이 놓이면 그 자리로 내려 준다 (질문마다 한 번만).
  const place = (part: 'turns' | 'now') => (e: LayoutChangeEvent) => {
    at.current[part] = e.nativeEvent.layout.y;
    const { turns, now, seen } = at.current;
    if (!asking || pending.seq === seen || turns === undefined || now === undefined || q.turns.length < 2) return;
    at.current.seen = pending.seq;
    scroller.current?.scrollTo({ y: turns + now - 12, animated: false });
  };
  const step = rechecking ? undefined : STEP_AT[q.status];

  return (
    // key: 불러오는 중의 Page 를 이어 쓰면 웹에서 scroller 가 비어 있다
    <Page key="turns" scroller={scroller}>
      {step ? <Steps labels={STEPS} current={step} /> : null}
      <View style={s.wrap}>
        <Pill label={rechecking ? '안전 확인 중' : STATUS_LABEL[q.status]} tone={q.status === 'FAILED' ? 'warn' : 'main'} testID="q-status" />
        {asking && q.max_questions ? <Text style={p.small} testID="q-count">질문 {q.turns.length} / 최대 {q.max_questions}</Text> : null}
      </View>
      {q.turns.length > 0 ? (
        <View style={b.turns} onLayout={place('turns')}>
          {q.turns.map(t => (
            <View key={t.seq} style={p.gap10} onLayout={asking && t.seq === q.pending_seq ? place('now') : undefined}>
              <Bubble now={asking && t.seq === q.pending_seq} text={t.question} testID={`q-${t.seq}`} />
              {t.answered ? <Bubble mine text={t.answer_unknown ? '모르겠어요' : t.answer ?? ''} testID={`a-${t.seq}`} /> : null}
            </View>
          ))}
        </View>
      ) : null}
      {waiting ? (
        <View testID="q-waiting" accessibilityLiveRegion="polite" style={b.waiting}>
          <ActivityIndicator aria-hidden size="large" color={color.primary} />
          <Text style={[p.strong, p.center]}>{rechecking ? '안전을 다시 확인하고 있어요. 잠시만 기다려 주세요…' : WAIT_TEXT[q.status]}</Text>
          <Text style={[p.small, p.center]}>화면을 나가도 계속 진행돼요. ‘내 사연’에서 다시 볼 수 있어요.</Text>
        </View>
      ) : null}
      {waiting && timedOut ? (
        <Card testID="q-timeout">
          <Split action={<Button title="다시 확인" testID="q-recheck" onPress={() => { restart(); refresh().catch(e => setError(errMsg(e))); }} />}>
            <Text style={s.body}>시간이 오래 걸리고 있어요. 다시 확인해 볼까요?</Text>
          </Split>
        </Card>
      ) : null}
      {q.status === 'FAILED' ? (
        <Card testID="q-failed">
          <Split action={<Button title="다시 시도" testID="q-retry" onPress={() => run(async () => { await casesApi.retry(id); await refresh(); })} />}>
            <Text style={p.strong}>처리하지 못했어요</Text>
            <Text style={s.body}>잠시 문제가 생겼어요. 다시 시도하면 이어서 진행해요.</Text>
            {q.failure?.code ? <Text style={p.small}>문의할 때 알려 줄 코드: {q.failure.code}</Text> : null}
          </Split>
        </Card>
      ) : null}
      {asking ? (
        <View style={p.gap10}>
          <Field label="답하기" value={text} onChangeText={setText} multiline maxLength={LIMITS.answer} testID="q-input"
            accessibilityLabel="질문에 대한 답" hint={`${text.length}/${LIMITS.answer}자 · 모르면 '모르겠어요'를 눌러도 돼요`} />
          <View style={b.actions}>
            <View style={b.send}><Button wide title="보내기" disabled={busy || !text.trim()} testID="q-send" onPress={() => send(false)} /></View>
            <View style={b.unknown}><Button wide title="모르겠어요" kind="ghost" disabled={busy} testID="q-unknown" onPress={() => send(true)} /></View>
          </View>
        </View>
      ) : null}
      {note ? <Note><Text style={p.small}>{note}</Text></Note> : null}
      <ErrorText message={error} />
      {q.can_skip && q.status === 'QUESTIONING' ? (
        <TextLink label="질문 그만 받고 분석하기" disabled={busy} testID="q-skip"
          onPress={() => run(async () => { await casesApi.skip(id); await refresh(); })} />
      ) : null}
      <Text style={p.small}>{q.disclaimer}</Text>
    </Page>
  );
}

const b = StyleSheet.create({
  turns: { gap: 12 },
  bubble: { maxWidth: '85%', paddingVertical: 10, paddingHorizontal: 14, borderRadius: 16 },
  ask: { alignSelf: 'flex-start', borderTopLeftRadius: 4, backgroundColor: color.chip },
  mine: { alignSelf: 'flex-end', borderTopRightRadius: 4, backgroundColor: color.primary },
  now: { maxWidth: '100%', paddingVertical: 14, borderWidth: 1, borderColor: color.primary },
  nowText: { fontSize: 16, fontWeight: '600', lineHeight: 24 },
  waiting: { alignItems: 'center', gap: 10, paddingVertical: 24 },
  actions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  send: { flexGrow: 2, flexBasis: 180 },
  unknown: { flexGrow: 1, flexBasis: 110 },
});
