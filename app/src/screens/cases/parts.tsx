// 서비스 3 화면이 함께 쓰는 배치 조각. 웹은 묶을 때 정해진 색 코드만 궁궐 색으로 바꾸므로 색은 kit 의 color 와 wash 만 쓴다.
// 웹에서는 role="button" 의 min-height 가 0 으로 덮이고 accessibilityState 가 무시된다: 누르는 높이 44 는 padding + lineHeight 로, 상태는 aria-* 로 준다.
import { ComponentRef, ReactNode, useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, KeyDownEvent, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { LIMITS } from '../../api/cases';
import { color, s } from '../../community/ui/kit';

export const wash = '#EEF1FB';
export type Tone = 'plain' | 'main' | 'warn' | 'danger';
const TONE: Record<Tone, string> = { plain: color.sub, main: color.primary, warn: color.warn, danger: color.danger };

export function Page({ children }: { children: ReactNode }) {
  return <ScrollView contentContainerStyle={[s.pad, p.page]} keyboardShouldPersistTaps="handled">{children}</ScrollView>;
}

/** 화면을 상태로 바꿔 끼울 때 쓰는 제목: focus 면 처음 그려질 때 초점을 여기로 옮긴다.
 *  화면 읽기 프로그램이 바뀐 화면을 제목부터 읽고, 웹에서는 키보드도 여기서 이어진다. */
function Heading({ children, style, focus }: { children: string; style: object; focus?: boolean }) {
  const ref = useRef<ComponentRef<typeof Text>>(null);
  useEffect(() => {
    if (!focus) return undefined;
    if (Platform.OS === 'web') {
      ref.current?.focus();
      return undefined;
    }
    const t = setTimeout(() => { if (ref.current) AccessibilityInfo.sendAccessibilityEvent(ref.current, 'focus'); }, 100); // 앱은 다 그려진 뒤에야 옮길 수 있다
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return <Text ref={ref} accessibilityRole="header" {...(focus && Platform.OS === 'web' ? { tabIndex: -1 } : null)} style={style}>{children}</Text>;
}

/** 화면 첫 문장. eyebrow 는 서비스 이름처럼 제목 위에 작게 붙는 말. */
export function Lead({ eyebrow, title, text, focus }: { eyebrow?: string; title?: string; text?: string; focus?: boolean }) {
  return (
    <View style={p.gap4}>
      {eyebrow ? <Text style={p.eyebrow}>{eyebrow}</Text> : null}
      {title ? <Heading focus={focus} style={p.leadTitle}>{title}</Heading> : null}
      {text ? <Text style={p.leadText}>{text}</Text> : null}
    </View>
  );
}

export function Section({ title, right, testID, focus, children }: { title: string; right?: ReactNode; testID?: string; focus?: boolean; children?: ReactNode }) {
  return (
    <View testID={testID} style={p.gap8}>
      <View style={p.sectionHead}>
        <Heading focus={focus} style={p.sectionTitle}>{title}</Heading>
        {right}
      </View>
      {children}
    </View>
  );
}

/** 테두리 없는 글자 버튼. expanded 를 주면 무언가를 펼치는 버튼이라고 알린다. */
export function TextLink({ label, onPress, testID, tone = 'main', disabled, expanded }: {
  label: string; onPress: () => void; testID?: string; tone?: Tone; disabled?: boolean; expanded?: boolean;
}) {
  return (
    <Pressable accessibilityRole="button" aria-expanded={expanded} testID={testID} disabled={disabled} onPress={onPress}
      style={[p.link, disabled && s.disabled]}>
      <Text style={[p.linkText, { color: TONE[tone] }]}>{label}</Text>
    </Pressable>
  );
}

/** 상태 표시. 주의·위험은 테두리로도 구분한다 (색만으로 나누지 않는다). */
export function Pill({ label, tone = 'plain', testID, accessibilityLabel }: { label: string; tone?: Tone; testID?: string; accessibilityLabel?: string }) {
  const outlined = tone === 'warn' || tone === 'danger';
  return (
    <Text testID={testID} accessibilityLabel={accessibilityLabel}
      style={[p.pill, { color: TONE[tone] }, outlined && { borderColor: TONE[tone], backgroundColor: color.bg }]}>
      {label}
    </Text>
  );
}

export const Chevron = () => <Text aria-hidden style={p.chevron}>›</Text>;

/** 다른 화면으로 가는 목록 줄. */
export function PressCard({ children, onPress, testID }: { children: ReactNode; onPress: () => void; testID?: string }) {
  return (
    <Pressable accessibilityRole="button" testID={testID} onPress={onPress} style={[s.card, p.pressCard]}>
      <View style={[p.fill, p.gap6]}>{children}</View>
      <Chevron />
    </Pressable>
  );
}

/** 동그라미 안 글자 하나. 뜻은 옆의 글이 말하므로 읽지 않는다. */
export function Mark({ text, on }: { text: string; on?: boolean }) {
  return (
    <View aria-hidden style={[p.mark, on && p.fillPrimary]}>
      <Text style={[p.markText, on && p.onPrimary]}>{text}</Text>
    </View>
  );
}

/** tall: 한 줄에 셋이 놓여 글 줄 수가 달라도 옆 타일과 높이를 맞춘다. */
export function Tile({ mark, title, text, onPress, testID, tall }: { mark: string; title: string; text: string; onPress: () => void; testID?: string; tall?: boolean }) {
  return (
    <Pressable accessibilityRole="button" testID={testID} onPress={onPress} style={[s.card, p.pressCard, tall && p.grow]}>
      <Mark text={mark} />
      <View style={p.fill}>
        <Text style={p.tileTitle}>{title}</Text>
        <Text style={p.small}>{text}</Text>
      </View>
      <Chevron />
    </Pressable>
  );
}

/** 가로 단계 표시. current 는 1부터. */
export function Steps({ labels, current }: { labels: readonly string[]; current: number }) {
  return (
    <View accessible role="group" accessibilityLabel={`${labels.length}단계 중 ${current}단계, ${labels[current - 1]}`} style={p.steps}>
      {labels.map((label, i) => {
        const n = i + 1;
        const on = n === current;
        const line = (reached: boolean, edge: boolean) => <View style={[p.stepLine, reached && p.fillPrimary, edge && p.unseen]} />;
        return (
          <View key={label} aria-hidden style={p.step}>
            <View style={p.stepTop}>
              {line(n <= current, n === 1)}
              <View style={[p.dot, n < current && p.dotDone, on && p.fillPrimary]}>
                <Text style={[p.dotText, n < current && p.primaryText, on && p.onPrimary]}>{n < current ? '✓' : n}</Text>
              </View>
              {line(n < current, n === labels.length)}
            </View>
            <Text style={[p.stepText, on && p.stepOn]}>{label}</Text>
          </View>
        );
      })}
    </View>
  );
}

function Fold({ title, summary, open, onToggle, testID, children }: {
  title: string; summary?: string; open: boolean; onToggle: () => void; testID?: string; children: ReactNode;
}) {
  return (
    <View style={p.fold}>
      <Pressable accessibilityRole="button" aria-expanded={open} testID={testID} onPress={onToggle} style={p.foldHead}>
        <Text style={[p.foldTitle, p.fill]}>{title}</Text>
        {summary ? <View><Pill label={summary} tone="main" /></View> : null}
        <Text aria-hidden style={p.foldMark}>{open ? '−' : '+'}</Text>
      </Pressable>
      {open ? <View style={p.foldBody}>{children}</View> : null}
    </View>
  );
}

/** 웹은 Space 로 button 만 눌러 준다: 고르기·탭도 Space 로 눌리게 한다. 앱에는 아무것도 더하지 않는다. */
export const spaceKey = (onPress: () => void) => Platform.OS === 'web' ? {
  onKeyDown: (e: KeyDownEvent) => {
    if (e.nativeEvent.key !== ' ') return;
    e.preventDefault(); // 페이지가 아래로 내려가지 않게
    if (!e.nativeEvent.repeat) onPress();
  },
} : null;

/** 한 줄 전체를 누르는 고르기. text 는 이름 아래 작은 설명, right 는 오른쪽 끝의 표시. */
export function OptionRow({ label, text, right, selected, onPress, testID, role }: {
  label: string; text?: string; right?: ReactNode; selected: boolean; onPress: () => void; testID?: string; role: 'radio' | 'checkbox';
}) {
  return (
    <Pressable accessibilityRole={role} aria-checked={selected} testID={testID} onPress={onPress} {...spaceKey(onPress)} style={[p.option, selected && p.optionOn]}>
      <View aria-hidden style={[p.box, role === 'radio' && p.round, selected && p.fillPrimary]}>
        {selected ? <Text style={p.check}>✓</Text> : null}
      </View>
      {text ? (
        <View style={p.fill}>
          <Text style={p.optionText}>{label}</Text>
          <Text style={p.small}>{text}</Text>
        </View>
      ) : <Text style={[p.optionText, p.fill]}>{label}</Text>}
      {right}
    </Pressable>
  );
}

export function Quote({ children }: { children: ReactNode }) {
  return (
    <View style={p.quote}>
      <Text style={p.small}>{children}</Text>
    </View>
  );
}

/** 초대 코드·확인값: 옮겨 적기 쉽게 크게. */
export function CodeBox({ children, testID }: { children: string; testID?: string }) {
  return (
    <View style={p.codeBox}>
      <Text selectable testID={testID} style={p.code}>{children}</Text>
    </View>
  );
}

/** 옅은 바탕의 짧은 안내. */
export function Note({ children, testID }: { children: ReactNode; testID?: string }) {
  return <View testID={testID} style={p.note}>{children}</View>;
}

/** 채워진 만큼 보여 주는 막대. 값은 옆의 글자가 말한다. */
export function Meter({ percent }: { percent: number }) {
  return (
    <View aria-hidden style={p.meter}>
      <View style={[p.meterFill, { width: `${percent}%` }]} />
    </View>
  );
}

const MORE = [
  { key: 'own_view', id: 'own', title: '내 생각', max: LIMITS.own_view, placeholder: '그때 내가 왜 그랬는지, 어떤 마음이었는지' },
  { key: 'partner_view', id: 'partner', title: '상대 입장 (아는 만큼만)', max: LIMITS.partner_view, placeholder: '상대가 뭐라고 했는지, 어떻게 설명했는지' },
  { key: 'background', id: 'bg', title: '배경', max: LIMITS.background, placeholder: '미리 정한 약속이 있었는지, 전에도 비슷한 일이 있었는지' },
  { key: 'question', id: 'q', title: '알고 싶은 것', max: LIMITS.question, placeholder: '이 일에서 가장 궁금한 것' },
  { key: 'relationship_period', id: 'period', title: '만난 기간', max: 100, placeholder: '예: 1년쯤' },
] as const;
type MoreKey = (typeof MORE)[number]['key'];

/** 선택 항목을 접어 둔 목록. 글은 부모가 들고 있어 접어도 남는다. values 에 있는 항목만 그린다. */
export function MoreFields({ values, onChange }: { values: Partial<Record<MoreKey, string>>; onChange: (key: MoreKey, value: string) => void }) {
  const [open, setOpen] = useState<Partial<Record<MoreKey, boolean>>>({});
  return (
    <Section title="더 알려 주면 정확해져요 (선택)">
      {MORE.map(({ key, id, title, max, placeholder }) => {
        const value = values[key];
        if (value === undefined) return null;
        const multiline = key !== 'relationship_period';
        return (
          <Fold key={key} title={title} summary={value.trim() ? '적음' : undefined} open={!!open[key]} testID={`open-${id}`}
            onToggle={() => setOpen(o => ({ ...o, [key]: !o[key] }))}>
            <TextInput value={value} onChangeText={v => onChange(key, v)} multiline={multiline} maxLength={max} testID={`f-${id}`}
              accessibilityLabel={title} placeholder={placeholder} placeholderTextColor={color.sub} style={[s.input, multiline && s.multi]} />
            <Text style={s.hint}>{value.length}/{max}자</Text>
          </Fold>
        );
      })}
    </Section>
  );
}

/** 여러 화면이 같이 쓰는 글자·칸 모양. */
export const p = StyleSheet.create({
  page: { gap: 18, paddingBottom: 28 },
  gap4: { gap: 4 },
  gap6: { gap: 6 },
  gap8: { gap: 8 },
  sections: { gap: 18 },
  empty: { paddingVertical: 12 },
  fill: { flex: 1, minWidth: 0 },
  grow: { flexGrow: 1 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  half: { flexGrow: 1, flexShrink: 1, flexBasis: 240, minWidth: 0 },
  unseen: { opacity: 0 },
  fillPrimary: { backgroundColor: color.primary, borderColor: color.primary },
  onPrimary: { color: '#fff' },
  primaryText: { color: color.primary },
  strong: { fontSize: 16, fontWeight: '700', color: color.text, lineHeight: 23 },
  small: { fontSize: 13, color: color.sub, lineHeight: 19 },
  center: { textAlign: 'center' },
  tall: { minHeight: 160 },
  eyebrow: { fontSize: 12, fontWeight: '700', color: color.primary, lineHeight: 17 },
  leadTitle: { fontSize: 19, fontWeight: '700', color: color.text, lineHeight: 27 },
  leadText: { fontSize: 14, color: color.sub, lineHeight: 21 },
  sectionHead: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', columnGap: 8 },
  sectionTitle: { fontSize: 15, fontWeight: '700', color: color.text, lineHeight: 22, flexShrink: 1 },
  link: { alignSelf: 'center', paddingVertical: 12, paddingHorizontal: 8, maxWidth: '100%' },
  linkText: { fontSize: 14, fontWeight: '600', lineHeight: 20, textAlign: 'center' },
  pill: { alignSelf: 'flex-start', fontSize: 12, fontWeight: '700', lineHeight: 16, paddingVertical: 2, paddingHorizontal: 9, borderRadius: 11, borderWidth: 1, borderColor: color.chip, backgroundColor: color.chip, overflow: 'hidden' },
  pressCard: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  contact: { fontSize: 20, fontWeight: '700', color: color.text, lineHeight: 28 },
  tileTitle: { fontSize: 15, fontWeight: '700', color: color.text, lineHeight: 21 },
  mark: { width: 36, height: 36, borderRadius: 18, backgroundColor: color.chip, alignItems: 'center', justifyContent: 'center' },
  markText: { fontSize: 15, fontWeight: '700', color: color.primary, lineHeight: 20 },
  chevron: { fontSize: 20, color: color.sub, lineHeight: 22 },
  steps: { flexDirection: 'row' },
  step: { flex: 1, minWidth: 0, gap: 5 },
  stepTop: { flexDirection: 'row', alignItems: 'center' },
  stepLine: { flex: 1, height: 2, backgroundColor: color.line },
  dot: { width: 26, height: 26, borderRadius: 13, borderWidth: 1, borderColor: color.line, backgroundColor: color.bg, alignItems: 'center', justifyContent: 'center' },
  dotDone: { backgroundColor: color.chip, borderColor: color.primary },
  dotText: { fontSize: 12, fontWeight: '700', color: color.sub, lineHeight: 16 },
  stepText: { fontSize: 12, color: color.sub, textAlign: 'center', lineHeight: 16, paddingHorizontal: 2 },
  stepOn: { color: color.primary, fontWeight: '700' },
  fold: { borderWidth: 1, borderColor: color.line, borderRadius: 12 },
  foldHead: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 12, paddingHorizontal: 14 },
  foldTitle: { fontSize: 15, fontWeight: '600', color: color.text, lineHeight: 20 },
  foldMark: { fontSize: 18, color: color.sub, lineHeight: 20 },
  foldBody: { paddingHorizontal: 14, paddingBottom: 14, gap: 6 },
  option: { flexDirection: 'row', alignItems: 'center', gap: 10, paddingVertical: 12, paddingHorizontal: 12, borderRadius: 12, borderWidth: 1, borderColor: color.line, backgroundColor: color.bg },
  optionOn: { borderColor: color.primary, backgroundColor: wash },
  optionText: { fontSize: 15, lineHeight: 21, color: color.text },
  box: { width: 20, height: 20, borderRadius: 6, borderWidth: 2, borderColor: color.sub, alignItems: 'center', justifyContent: 'center' },
  round: { borderRadius: 10 },
  check: { color: '#fff', fontSize: 12, fontWeight: '700', lineHeight: 14 },
  quote: { borderLeftWidth: 3, borderLeftColor: color.line, paddingLeft: 10 },
  codeBox: { backgroundColor: color.chip, borderRadius: 12, paddingVertical: 18, paddingHorizontal: 12, alignItems: 'center' },
  code: { fontSize: 24, fontWeight: '700', letterSpacing: 3, color: color.text, textAlign: 'center', lineHeight: 32 },
  note: { backgroundColor: color.chip, borderRadius: 12, padding: 14, gap: 4 },
  meter: { height: 10, borderRadius: 5, backgroundColor: color.line, overflow: 'hidden' },
  meterFill: { height: 10, borderRadius: 5, backgroundColor: color.primary },
});
