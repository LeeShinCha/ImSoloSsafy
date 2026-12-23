// 세 사람 이상 사연의 '사람별 책임 비중'. 비율·관계·문장은 모두 서버가 준 값이고 여기서 사람을 만들어 넣지 않는다
// ('친구들' 처럼 묶어서만 나온 사람들은 이름표 하나로 와서, 목록이 입력한 인원보다 짧을 수 있다).
import { StyleSheet, Text, View } from 'react-native';

import type { OtherShare, Verdict } from '../../api/cases';
import { color } from '../../community/ui/kit';
import { NO_SHARE_TEXT, PEOPLE_NOTES, peopleSumText, peopleText } from './labels';
import { p } from './parts';

/** 세 사람 이상으로 본 판정인가. 두 사람 사연은 others 가 비어 있고 responsibility_others 가 0 이다. */
export const hasPeople = (v: Pick<Verdict, 'others' | 'responsibility_others'>): boolean =>
  (v.others?.length ?? 0) > 0 || (v.responsibility_others ?? 0) > 0;

/** 사람마다의 칠: A·B 는 두 사람 결과와 같은 색, 제3자는 테두리를 두른 옅은 칸과 짙은 칸이 번갈아 나온다 (색만으로 나누지 않는다: 이름표와 숫자가 늘 함께 있다). */
const fillOf = (i: number) => (i === 0 ? st.a : i === 1 ? st.b : i % 2 === 0 ? st.pale : st.solid);

/** 막대 아래 이름표를 하나씩 놓을 수 있는 가장 작은 몫. 이보다 좁은 칸이 있으면 제3자를 'C~J' 로 묶어 적는다. */
const MIN_TAG = 6;
function tagsOf(others: { label: string; percent: number }[]) {
  const some = others.filter(x => x.percent > 0);
  if (some.every(x => x.percent >= MIN_TAG)) return some;
  const [first, last] = [some[0].label, some[some.length - 1].label];
  return [{ label: some.length === 2 ? `${first}·${last}` : `${first}~${last}`, percent: 1 }];
}

/** 모두를 합쳐 100% 인 막대. 숫자는 옆의 글이 말하므로 읽지 않는다. tags=false 면 이름표 줄을 빼고, 부르는 쪽이 범례를 둔다. */
export function PeopleBar({ a, b, others, tags = true }: { a: number; b: number; others: { label: string; percent: number }[]; tags?: boolean }) {
  const rest = Math.max(100 - a - b, 0);
  const grow = (percent: number) => ({ flexGrow: percent, flexShrink: 1, flexBasis: 0, minWidth: 0 });
  return (
    <View aria-hidden style={p.gap4} testID="people-bar">
      <View style={st.bar}>
        <View style={[st.cell, st.a, grow(a)]} />
        <View style={[st.cell, st.b, grow(b)]} />
        {rest > 0 ? (
          <View style={[st.group, st.track, grow(rest)]}>
            {others.map((x, i) => (x.percent > 0 ? <View key={x.label} style={[st.cell, fillOf(i + 2), grow(x.percent)]} /> : null))}
          </View>
        ) : null}
      </View>
      {tags ? (
        <View style={st.tags}>
          <Text style={[st.tag, grow(a)]}>A</Text>
          <Text style={[st.tag, grow(b)]}>B</Text>
          {rest > 0 && others.some(x => x.percent > 0) ? (
            <View style={[st.group, grow(rest)]}>
              {tagsOf(others).map(x => <Text key={x.label} style={[st.tag, grow(x.percent)]}>{x.label}</Text>)}
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

function PersonRow({ label, who, percent, text, index }: { label: string; who: string; percent: number; text?: string; index: number }) {
  return (
    <View role="listitem" testID={`person-${label}`} style={[st.row, !text && st.short]}>
      <View style={p.mark}><Text style={p.markText}>{label}</Text></View>
      <View style={p.fill}>
        <View style={st.head}>
          <View style={[st.who, p.fill]}>
            {percent > 0 ? <View aria-hidden style={[st.dot, fillOf(index)]} /> : null}
            <Text style={[p.tileTitle, st.shrink]}>{who}</Text>
          </View>
          <Text style={[st.percent, percent === 0 && st.none]}>{percent}%</Text>
        </View>
        {text ? <Text style={p.small}>{text}</Text> : null}
      </View>
    </View>
  );
}

/** 결과 화면의 사람별 책임 비중: 한 문장, 막대, 사람마다 한 줄, 고정 안내 두 문장. */
export function PeopleShare({ v }: { v: Verdict }) {
  const a = v.responsibility_a!;
  const b = v.responsibility_b!;
  const others: OtherShare[] = v.others ?? [];
  return (
    <View testID="people-share" style={st.stack}>
      <View style={p.gap4}>
        <Text accessibilityRole="header" style={st.label}>사람별 책임 비중</Text>
        <Text style={st.verdict} testID="responsibility-text">{peopleText(a, b, others)}</Text>
      </View>
      <PeopleBar a={a} b={b} others={others} />
      <Text style={p.small} testID="people-sum">{peopleSumText(a, b, others)}</Text>
      <View role="list" style={st.rows}>
        <PersonRow index={0} label="A" who="나" percent={a} />
        <PersonRow index={1} label="B" who="상대" percent={b} />
        {others.map((x, i) => (
          <PersonRow key={x.label} index={i + 2} label={x.label} who={x.who} percent={x.percent} text={x.percent > 0 ? x.role : NO_SHARE_TEXT} />
        ))}
      </View>
      <View style={p.gap4} testID="people-notes">
        {PEOPLE_NOTES.map(line => <Text key={line} style={p.small}>{line}</Text>)}
      </View>
    </View>
  );
}

/** 공개 화면: 제3자는 합계만 온다. 막대와 같은 칠의 범례에 숫자를 함께 적는다. */
export function PublicShare({ a, b, others }: { a: number; b: number; others: number }) {
  const parts = [['A', a], ['B', b], ['그 밖의 사람', others]] as const;
  return (
    <View testID="public-share" style={p.gap6}>
      <Text style={p.optionText}>책임 비율</Text>
      <PeopleBar a={a} b={b} others={[{ label: 'others', percent: others }]} tags={false} />
      <View style={st.legend}>
        {parts.map(([name, percent], i) => (
          <View key={name} style={st.who}>
            <View aria-hidden style={[st.dot, fillOf(i)]} />
            <Text style={p.optionText}>{name} {percent}%</Text>
          </View>
        ))}
      </View>
    </View>
  );
}

const st = StyleSheet.create({
  stack: { gap: 12 },
  label: { fontSize: 14, fontWeight: '700', color: color.sub, lineHeight: 20 },
  verdict: { fontSize: 20, fontWeight: '800', color: color.text, letterSpacing: -0.5, lineHeight: 29 },
  bar: { flexDirection: 'row', height: 16, gap: 2, borderRadius: 4, overflow: 'hidden' },
  tags: { flexDirection: 'row', gap: 2 },
  group: { flexDirection: 'row', gap: 2 },
  track: { backgroundColor: color.line },
  cell: { height: 16, borderRadius: 2 },
  tag: { fontSize: 12, fontWeight: '700', color: color.text, lineHeight: 16, textAlign: 'center' },
  a: { backgroundColor: color.love },
  b: { backgroundColor: color.leaf },
  pale: { backgroundColor: color.line, borderWidth: 1, borderColor: color.sub },
  solid: { backgroundColor: color.sub },
  rows: { gap: 14 },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: 12 },
  short: { alignItems: 'center' },
  head: { flexDirection: 'row', alignItems: 'baseline', gap: 10 },
  who: { flexDirection: 'row', alignItems: 'center', gap: 7 },
  shrink: { flexShrink: 1 },
  dot: { width: 11, height: 11, borderRadius: 3 },
  percent: { fontSize: 20, fontWeight: '700', color: color.text, lineHeight: 26, textAlign: 'right' },
  none: { color: color.sub },
  legend: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 14, rowGap: 2 },
});
