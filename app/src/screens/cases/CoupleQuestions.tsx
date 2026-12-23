import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';

import { CoupleAnswers, coupleApi, CoupleQuestion, LIMITS, Safety } from '../../api/cases';
import { color, s } from '../../community/ui/kit';
import { useLock } from '../../community/ui/useLock';
import { SafetyView } from './CaseSafety';
import { confirmAlert, coupleMsg, isGone, useGen } from './coupleShared';
import { Button, Card, ErrorText, Loading, p, Section } from './parts';

/** 고정 질문: 첫 제출이 최종이다. 상대의 답은 둘 다 답한 뒤(REVEALED)에만 보인다. */
export function CoupleQuestions({ linkId, canAnswer, onGone }: { linkId: number; canAnswer: boolean; onGone: () => void }) {
  const [data, setData] = useState<CoupleAnswers | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [safety, setSafety] = useState<Safety | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { busy, run } = useLock();
  const gen = useGen();

  const fail = useCallback((e: unknown) => {
    setError(coupleMsg(e));
    if (isGone(e)) { gen.bump(); setData(null); setDrafts({}); onGone(); }
  }, [gen, onGone]);

  const load = useCallback(async () => {
    const n = gen.start();
    try {
      const d = await coupleApi.answers(linkId);
      if (gen.ok(n)) { setData(d); setError(null); }
    } catch (e) {
      if (gen.ok(n)) fail(e);
    }
  }, [gen, linkId, fail]);
  useEffect(() => { load(); }, [load]);

  const submit = (q: CoupleQuestion) => {
    const text = (drafts[q.code] ?? '').trim();
    if (!text) return;
    confirmAlert('제출할까요?', '제출하면 고칠 수 없어요. 상대도 답해야 서로의 답이 보여요.', '제출', () => {
      run(async () => {
        const n = gen.start();
        try {
          const r = await coupleApi.submitAnswer(linkId, q.code, text);
          if (!gen.ok(n)) return;
          if (!r.saved) {
            // 보류: 저장하지 않았다. 안내는 입력한 사람에게만 보이고, 입력 초안은 비운다.
            setDrafts(d => ({ ...d, [q.code]: '' }));
            setSafety(r.safety ?? { guidance: '지금은 이 답을 저장하지 않았어요. 힘들다면 아래 도움을 받아 보세요.', contacts: [] });
            return;
          }
          setDrafts(d => ({ ...d, [q.code]: '' }));
          setError(null);
          await load();
        } catch (e) {
          if (gen.ok(n)) fail(e);
        }
      });
    });
  };

  if (safety) {
    return (
      <View style={p.gap10} testID="couple-answer-safety">
        <SafetyView safety={safety} />
        <Text style={p.small}>이 답은 저장되지 않았어요.</Text>
        <Button title="질문으로 돌아가기" kind="ghost" testID="couple-answer-safety-back" onPress={() => setSafety(null)} />
      </View>
    );
  }
  return (
    <Section title="같이 답하는 질문" testID="couple-questions">
      {data ? <Text style={p.small} testID="couple-questions-notice">{data.notice}</Text> : error ? null : <Loading />}
      <ErrorText message={error} onRetry={data ? undefined : load} />
      {data?.questions.map(q => (
        <Card key={q.code} testID={`cq-${q.code}`}>
          <Text style={p.strong}>{q.text}</Text>
          {q.state === 'OPEN' && !canAnswer ? (
            <Text style={p.small} testID={`cq-state-${q.code}`}>지금은 답할 수 없어요.</Text>
          ) : q.state === 'OPEN' ? (
            <>
              <TextInput multiline maxLength={LIMITS.answer} value={drafts[q.code] ?? ''} placeholder="내 답"
                placeholderTextColor={color.sub} accessibilityLabel="내 답"
                onChangeText={t => setDrafts(d => ({ ...d, [q.code]: t }))} testID={`cq-input-${q.code}`} style={[s.input, s.multi]} />
              <Text style={p.small}>한 번 제출하면 고칠 수 없어요. 연락처·계정 같은 개인정보는 빼고 적어 주세요.</Text>
              <Button title="제출하기" testID={`cq-submit-${q.code}`} disabled={busy || !(drafts[q.code] ?? '').trim()} onPress={() => submit(q)} />
              <Text style={[p.small, p.center]} testID={`cq-state-${q.code}`}>둘 다 답해야 서로의 답이 보여요.</Text>
            </>
          ) : (
            <View style={p.grid}>
              <View style={[p.half, c.answer]}>
                <Text style={p.eyebrow}>내 답</Text>
                <Text style={s.body} testID={`cq-mine-${q.code}`}>{q.my_answer}</Text>
              </View>
              {q.state === 'REVEALED' && q.partner_answer ? (
                <View style={[p.half, c.answer]}>
                  <Text style={p.eyebrow}>상대의 답</Text>
                  <Text style={s.body} testID={`cq-partner-${q.code}`}>{q.partner_answer}</Text>
                </View>
              ) : (
                <View style={[p.half, c.answer]}>
                  <Text style={p.small} testID={`cq-state-${q.code}`}>{canAnswer ? '상대가 아직 답하지 않았어요' : '지금은 상대의 답을 볼 수 없어요'}</Text>
                </View>
              )}
            </View>
          )}
        </Card>
      ))}
    </Section>
  );
}

const c = StyleSheet.create({ answer: { gap: 4, padding: 12, borderRadius: 12, backgroundColor: color.chip } });
