// 사연 쓰기의 '등장인물': 둘만(무료) / 셋 이상(플러스), 인원 입력, 이름표 안내, 예시.
import { StyleSheet, Text, TextInput, View } from 'react-native';

import type { PlusPlan } from '../../api/cases';
import { Card, color, s } from '../../community/ui/kit';
import type { Cast } from './draft';
import { nameTags } from './labels';
import { Note, OptionRow, p, Pill, Quote, Section, TextLink } from './parts';
import { Plus, PlusBadge } from './plusShared';

const FREE_PEOPLE = 2;
const MAX_PEOPLE = 10;

/** 입력한 인원 검사. n 은 쓸 수 있는 인원일 때만 있고, 아니면 hint(제출 막는 까닭)가 있다. */
export function checkCount(count: string, plan?: PlusPlan | null): { n: number | null; few: boolean; hint: string | null } {
  const free = plan?.free_people ?? FREE_PEOPLE;
  const max = plan?.max_people ?? MAX_PEOPLE;
  if (!count) return { n: null, few: false, hint: '사연에 모두 몇 명이 나오는지 적어 주세요.' };
  const n = Number(count);
  if (n <= free) return { n: null, few: true, hint: `셋 이상일 때만 인원을 적어요. 둘이면 ‘둘만 나와요’를 골라 주세요.` };
  if (n > max) return { n: null, few: false, hint: `인원은 ${max}명까지 적을 수 있어요.` };
  return { n, few: false, hint: null };
}

export function CastSection({ cast, count, plus, clarify, focus, onTwo, onMany, onCount }: {
  cast: Cast; count: string; plus: Plus; clarify: boolean; focus: boolean;
  onTwo: () => void; onMany: () => void; onCount: (v: string) => void;
}) {
  const plan = plus.data?.plan;
  const max = plan?.max_people ?? MAX_PEOPLE;
  const { few, hint } = checkCount(count, plan);
  return (
    <Section title="사연에 몇 명이 나오나요?" testID="cast-choice" focus={focus}>
      {clarify ? <Text style={p.small}>글을 쓰는 사람이 아니라, 이야기에 나오는 사람 수예요.</Text> : null}
      <View accessibilityRole="radiogroup" style={p.grid}>
        <View style={p.half}>
          <OptionRow role="radio" label="둘만 나와요" text="나와 연인의 이야기예요" right={<View><Pill label="무료" /></View>}
            selected={cast === 'TWO'} onPress={onTwo} testID="cast-two" />
        </View>
        <View style={p.half}>
          <OptionRow role="radio" label="셋 이상 나와요" text={plus.active ? `친구·가족을 더해 ${max}명까지` : '플러스를 시작하면 열려요'} right={<PlusBadge locked={!plus.active} />}
            selected={cast === 'MANY'} onPress={onMany} testID="cast-many" />
        </View>
      </View>
      {cast === 'MANY' ? (
        <View style={c.count}>
          <Text style={s.label}>자신과 연인, 그리고 제3자들까지 총 몇 명인가요?</Text>
          <View style={s.row}>
            <TextInput value={count} onChangeText={v => onCount(v.replace(/\D/g, ''))} keyboardType="number-pad" inputMode="numeric" maxLength={2}
              testID="f-headcount" accessibilityLabel="자신과 연인, 그리고 제3자들까지 총 몇 명인가요?" style={[s.input, c.number]} />
            <Text style={s.body}>명</Text>
          </View>
          <View aria-live="polite">
            {few ? (
              <View testID="headcount-few" style={c.few}>
                <Text style={[s.body, c.shrink]}>둘이면 무료로 쓸 수 있어요.</Text>
                <TextLink label="‘둘만 나와요’로 바꾸기" testID="headcount-to-two" onPress={onTwo} />
              </View>
            ) : count && hint ? <Text style={c.wrong} testID="headcount-error">{hint}</Text>
              : <Text style={p.small} testID="headcount-help">나와 연인을 포함해 3명부터 {max}명까지 적을 수 있어요.</Text>}
          </View>
        </View>
      ) : null}
    </Section>
  );
}

const TAG_WHO: Record<string, string> = { A: '나', B: '연인' };

/** 세 사람 이상일 때의 이름 안내. 인원을 적으면 그 수만큼 이름표를 보여 준다. */
export function CastGuide({ n }: { n: number | null }) {
  return (
    <Note testID="guide-cast">
      <Text style={p.strong}>이름은 A, B, C로 써 주세요</Text>
      <Text style={p.small}>나는 A, 연인은 B, 다른 사람은 나온 순서대로 C, D…로 써 주세요. 처음 나올 때 “B의 친구 C”처럼 누구인지 함께 적어 주세요.</Text>
      {n ? (
        <View testID="name-tags" accessible accessibilityLabel={`이번 사연의 이름표: ${nameTags(n).join(', ')}`} style={[s.wrap, c.tags]}>
          {nameTags(n).map(tag => <View key={tag} style={c.tag}><Text style={c.tagText}>{TAG_WHO[tag] ? `${tag} ${TAG_WHO[tag]}` : tag}</Text></View>)}
        </View>
      ) : null}
      <Text style={p.small}>
        실명, 학교·반, 연락처는 쓰지 말아 주세요. 이름과 연락처 같은 정보는 서버가 한 번 더 가리지만 완벽하지 않아요.
        추측은 “추측인데”라고 적어 주세요. 하루에 2건까지 쓸 수 있어요.
      </Text>
    </Note>
  );
}

/** 사용자가 준 이야기를 1인칭으로 다듬은 것. 없던 사실을 더하지 않는다. 글쓴이는 A. */
export const EXAMPLE = {
  title: '끊겠다던 담배, 친구와 피우다 걸렸어요',
  event: [
    '저(A)와 B는 연인이에요. 저는 담배 냄새가 싫어서 B에게 담배를 끊으라고 했고, B는 끊겠다고 약속했어요.',
    '그런데 1주일 뒤, B가 친구 C와 담배를 피우다가 걸렸어요. 그때 C가 “뭐 이런 걸 가지고 잡혀 사냐? 그냥 피워라.”라고 말했어요.',
    '이 일을 시작으로 저와 B 사이에 갈등이 시작됐어요.',
  ].join('\n'),
  count: '3',
};

export function CastExample({ filled, onFill }: { filled: boolean; onFill: () => void }) {
  return (
    <Card testID="cast-example">
      <Text style={p.strong}>이렇게 쓰면 돼요 · 세 사람 예시</Text>
      <Text style={p.optionText}>{EXAMPLE.title}</Text>
      <Quote>{EXAMPLE.event}</Quote>
      <View aria-live="polite">
        {filled ? <Text style={[p.small, p.center, p.empty]} testID="example-filled">아래 제목과 내용에 예시를 넣었어요. 고쳐 쓸 수 있어요.</Text>
          : <TextLink label="예시로 채우기" testID="example-fill" onPress={onFill} />}
      </View>
    </Card>
  );
}

const c = StyleSheet.create({
  count: { gap: 8, paddingTop: 6 },
  number: { width: 84, textAlign: 'center', fontSize: 18, fontWeight: '700' },
  shrink: { flexShrink: 1 },
  few: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: 4 },
  wrong: { fontSize: 14, color: color.danger, lineHeight: 20 },
  tags: { paddingVertical: 4 },
  tag: { paddingVertical: 3, paddingHorizontal: 10, borderRadius: 8, borderWidth: 1, borderColor: color.line, backgroundColor: color.bg },
  tagText: { fontSize: 13, fontWeight: '700', color: color.text, lineHeight: 18 },
});
