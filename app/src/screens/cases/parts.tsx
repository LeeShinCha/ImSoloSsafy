// 서비스 3 화면이 함께 쓰는 배치 조각. 색은 kit 의 color 만 쓴다.
// 웹에서는 role="button" 의 min-height 가 0 으로 덮이고 accessibilityState 가 무시된다: 누르는 높이 44 는 padding + lineHeight 로, 상태는 aria-* 로 준다.
// 간격·글자·버튼·상태의 규칙은 docs/impl-2-3-4/DESIGN-impl3.md 에 적어 두었다.
import { Children, ComponentRef, ReactNode, Ref, useEffect, useRef, useState } from 'react';
import {
  AccessibilityInfo, ActivityIndicator, BackHandler, KeyDownEvent, Platform, Pressable, PressableStateCallbackType, ScrollView, StyleProp, StyleSheet, Text,
  TextInput, useWindowDimensions, View, ViewStyle,
} from 'react-native';

import { LIMITS } from '../../api/cases';
import { color, s } from '../../community/ui/kit';

export const wash = color.wash;
export type Tone = 'plain' | 'main' | 'warn' | 'danger';
const TONE: Record<Tone, string> = { plain: color.sub, main: color.text, warn: color.warn, danger: color.danger };

/** head 는 스크롤과 함께 올라가지 않는 줄 (BackBar). */
export function Page({ children, head, scroller }: { children: ReactNode; head?: ReactNode; scroller?: Ref<ComponentRef<typeof ScrollView>> }) {
  const body = <ScrollView ref={scroller} contentContainerStyle={[s.pad, p.page]} keyboardShouldPersistTaps="handled">{children}</ScrollView>;
  return head ? <View style={p.whole}>{head}{body}</View> : body;
}

const WEB = Platform.OS === 'web';
/** 웹의 키보드 초점 테두리를 버튼 색으로 (브라우저 기본은 검정·파랑). 초점이 없을 때는 그려지지 않는다. 앱에서는 늘 그려지므로 넣지 않는다. */
const ring = WEB ? { outlineColor: color.primary, outlineWidth: 2, outlineOffset: 2 } : null;
type Feel = 'box' | 'bare' | 'fill';
/** 누르는 것의 반응: 누르는 동안과 (웹) 마우스를 올렸을 때 모양이 바뀐다. box 는 테두리 있는 칸, bare 는 글자만, fill 은 색이 찬 버튼. */
export const feel = (base: StyleProp<ViewStyle>, kind: Feel = 'box') => (state: PressableStateCallbackType): StyleProp<ViewStyle> => [
  ring, base, (state as { hovered?: boolean }).hovered && over[kind], state.pressed && down[kind],
];

/** kit 의 버튼과 같은 모양에 누른 반응을 더했다. 넓은 화면에서 끝없이 늘어나지 않는다 (wide 는 옆 버튼과 줄을 나눠 쓸 때). */
export function Button({ title, onPress, kind = 'primary', disabled, testID, wide }: {
  title: string; onPress: () => void; kind?: 'primary' | 'ghost' | 'danger'; disabled?: boolean; testID?: string; wide?: boolean;
}) {
  return (
    <Pressable accessibilityRole="button" testID={testID} disabled={disabled} onPress={onPress}
      style={feel([s.btn, p.btn, kind === 'primary' && s.btnPrimary, kind === 'danger' && s.btnDanger, wide && p.btnWide, disabled && s.disabled], kind === 'ghost' ? 'box' : 'fill')}>
      <Text style={[s.btnText, p.btnText, kind !== 'ghost' && s.btnTextOn]}>{title}</Text>
    </Pressable>
  );
}

/** 글과 그 글에 딸린 버튼 하나. 넓은 화면에서는 옆에, 좁은 화면에서는 아래에 놓인다. */
export function Split({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <View style={p.split}>
      <View style={p.splitText}>{children}</View>
      {action ? <View style={p.splitAct}>{action}</View> : null}
    </View>
  );
}

export function Card({ children, testID, style }: { children: ReactNode; testID?: string; style?: StyleProp<ViewStyle> }) {
  return <View testID={testID} style={[s.card, p.card, style]}>{children}</View>;
}

/** 불러오는 중. 무엇을 기다리는지 글로도 말한다. */
export function Loading({ text = '불러오는 중이에요' }: { text?: string }) {
  return (
    <View accessibilityLiveRegion="polite" style={p.loading}>
      <ActivityIndicator aria-hidden color={color.primary} />
      <Text style={p.small}>{text}</Text>
    </View>
  );
}

/** 오류. 화면 읽기 프로그램에 바로 알리고, onRetry 를 주면 그 자리에서 다시 불러온다. */
export function ErrorText({ message, onRetry, retryID }: { message?: string | null; onRetry?: () => void; retryID?: string }) {
  if (!message) return null;
  return (
    <View accessibilityRole="alert" accessibilityLiveRegion="polite" style={p.problem}>
      <View aria-hidden style={p.bang}><Text style={p.bangText}>!</Text></View>
      <Text testID="error" style={p.problemText}>{message}</Text>
      {onRetry ? <TextLink left label="다시 불러오기" testID={retryID} onPress={onRetry} /> : null}
    </View>
  );
}

/** 아직 아무것도 없을 때: 지금 상태 한 줄과, 있으면 다음에 할 일 한 줄. */
export function Empty({ title, text, testID }: { title: string; text?: string; testID?: string }) {
  return (
    <Note>
      <Text testID={testID} style={[s.body, p.center]}>{title}</Text>
      {text ? <Text style={[p.small, p.center]}>{text}</Text> : null}
    </Note>
  );
}

/** 사연 첫 화면 안에서 상태로 바꿔 끼우는 화면(커플·플러스)의 머리줄. 다른 화면의 '‹' 줄(community/Stack)과 같은 자리·같은 모양이다.
 *  안드로이드의 뒤로 버튼도 같은 곳으로 보낸다 (그러지 않으면 사연 화면을 통째로 벗어난다).
 *  onBack 이 없으면 제목만 보인다: 한 번만 보이는 코드를 실수로 닫지 않게, 아래의 버튼으로만 나가는 화면. */
export function BackBar({ title, onBack, testID }: { title: string; onBack?: () => void; testID?: string }) {
  const go = useRef(onBack);
  go.current = onBack;
  const can = !!onBack;
  useEffect(() => {
    if (Platform.OS !== 'android' || !can) return undefined;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => { go.current?.(); return true; });
    return () => sub.remove();
  }, [can]);
  return (
    <View style={p.backBar}>
      {onBack ? (
        <Pressable accessibilityRole="button" accessibilityLabel="뒤로" testID={testID} onPress={onBack} style={feel(p.back, 'bare')}>
          <Text aria-hidden style={p.backText}>‹</Text>
        </Pressable>
      ) : null}
      <Text accessibilityRole="header" numberOfLines={1} style={[p.backTitle, !onBack && p.backAlone]}>{title}</Text>
    </View>
  );
}

/** 화면 맨 아래의 글자 버튼. 돌아가기·새로고침은 한 줄에 모으고, 되돌리기 어려운 동작(danger)은 선을 그어 떼어 놓는다. */
export function Foot({ children, danger }: { children?: ReactNode; danger?: ReactNode }) {
  const some = Children.toArray(children).length > 0;
  if (!some && !danger) return null;
  return (
    <View>
      {some ? <View style={p.footRow}>{children}</View> : null}
      {danger ? <View style={p.footDanger}>{danger}</View> : null}
    </View>
  );
}

const noRing = { outlineStyle: 'none' } as object; // 누를 수 없는 제목이라 초점 테두리는 그리지 않는다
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
  return <Text ref={ref} accessibilityRole="header" {...(focus && WEB ? { tabIndex: -1 } : null)} style={[style, focus && WEB && noRing]}>{children}</Text>;
}

/** 화면 첫 문장. name 은 서비스 이름이고, 제목 위에 따로 올리지 않고 아래 설명과 한 줄로 읽힌다. */
export function Lead({ name, title, text, focus }: { name?: string; title?: string; text?: string; focus?: boolean }) {
  return (
    <View style={p.gap4}>
      {title ? <Heading focus={focus} style={p.leadTitle}>{title}</Heading> : null}
      {name || text ? (
        <View style={p.leadLine}>
          {name ? <Text style={[p.leadText, p.leadName]}>{name}</Text> : null}
          {text ? <Text style={[p.leadText, p.shrinkText]}>{text}</Text> : null}
        </View>
      ) : null}
    </View>
  );
}

export function Section({ title, right, testID, focus, children }: { title: string; right?: ReactNode; testID?: string; focus?: boolean; children?: ReactNode }) {
  return (
    <View testID={testID} style={p.gap10}>
      <View style={p.sectionHead}>
        <Heading focus={focus} style={p.sectionTitle}>{title}</Heading>
        {right}
      </View>
      {children}
    </View>
  );
}

/** 테두리 없는 글자 버튼. expanded 를 주면 무언가를 펼치는 버튼이라고 알린다. left 는 칸 안에서 다른 글과 왼쪽을 맞출 때. */
export function TextLink({ label, onPress, testID, tone = 'main', disabled, expanded, left }: {
  label: string; onPress: () => void; testID?: string; tone?: Tone; disabled?: boolean; expanded?: boolean; left?: boolean;
}) {
  return (
    <Pressable accessibilityRole="button" aria-expanded={expanded} testID={testID} disabled={disabled} onPress={onPress}
      style={feel([p.link, left && p.linkLeft, disabled && s.disabled], 'bare')}>
      <Text style={[p.linkText, left && p.textLeft, { color: TONE[tone] }]}>{label}</Text>
    </Pressable>
  );
}

/** 상태 표시. 주의·위험은 테두리로도 구분한다 (색만으로 나누지 않는다). 주의 색은 작은 글자로 읽기 어려워 테두리에만 쓴다.
 *  dashed: 직접 쓴 내용이 아니라 AI 가 짐작한 것 (웹 판정단의 'AI 추정' 과 같은 점선). */
export function Pill({ label, tone = 'plain', dashed, testID, accessibilityLabel }: {
  label: string; tone?: Tone; dashed?: boolean; testID?: string; accessibilityLabel?: string;
}) {
  const outlined = tone === 'warn' || tone === 'danger';
  return (
    <Text testID={testID} accessibilityLabel={accessibilityLabel}
      style={[p.pill, { color: tone === 'warn' ? color.text : TONE[tone] }, outlined && { borderColor: TONE[tone], backgroundColor: color.bg }, dashed && p.dashed]}>
      {label}
    </Text>
  );
}

export const Chevron = () => <Text aria-hidden style={p.chevron}>›</Text>;

/** 다른 화면으로 가는 목록 줄. */
export function PressCard({ children, onPress, testID }: { children: ReactNode; onPress: () => void; testID?: string }) {
  return (
    <Pressable accessibilityRole="button" testID={testID} onPress={onPress} style={feel([s.card, p.card, p.pressCard])}>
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

type TileProps = { title: string; text: string; onPress: () => void; testID?: string };

export function Tile({ title, text, onPress, testID }: TileProps) {
  return (
    <Pressable accessibilityRole="button" testID={testID} onPress={onPress} style={feel([s.card, p.pressCard, p.grow])}>
      <View style={p.fill}>
        <Text style={p.tileTitle}>{title}</Text>
        <Text style={p.small}>{text}</Text>
      </View>
      <Chevron />
    </Pressable>
  );
}

/** 나란히 놓는 입구들. 좁은 화면에서는 짧은 이름(short)만 한 줄에 세워, 아래의 목록이 첫 화면에 보이게 한다 (설명은 읽어 주기로 남는다). */
export function Tiles({ items }: { items: (TileProps & { short: string })[] }) {
  const narrow = useWindowDimensions().width < 560;
  if (items.length === 0) return null;
  if (!narrow) return <View style={[p.grid, p.entries]}>{items.map(({ short: _, ...x }) => <View key={x.title} style={p.half}><Tile {...x} /></View>)}</View>;
  return (
    <View style={p.trio}>
      {items.map(x => (
        <Pressable key={x.title} accessibilityRole="button" accessibilityLabel={`${x.title}, ${x.text}`} testID={x.testID} onPress={x.onPress} style={feel(p.mini, 'bare')}>
          <Text style={p.miniTitle}>{x.short}</Text>
          <Chevron />
        </Pressable>
      ))}
    </View>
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
      <Pressable accessibilityRole="button" aria-expanded={open} testID={testID} onPress={onToggle} style={feel(p.foldHead, 'bare')}>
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
    <Pressable accessibilityRole={role} aria-checked={selected} testID={testID} onPress={onPress} {...spaceKey(onPress)} style={feel([p.option, selected && p.optionOn])}>
      <View aria-hidden style={[p.box, role === 'radio' && p.round, selected && p.fillLove]}>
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

/** 점으로 시작하는 한 줄. 두 줄로 넘어가도 점 아래로 말려 들어가지 않는다. */
export function Dotted({ children, testID }: { children: string; testID?: string }) {
  return (
    <View style={p.dotted}>
      <Text aria-hidden style={s.body}>•</Text>
      <Text testID={testID} style={[s.body, p.fill]}>{children}</Text>
    </View>
  );
}

/** 옅은 바탕의 짧은 안내. */
export function Note({ children, testID }: { children: ReactNode; testID?: string }) {
  return <View testID={testID} style={p.note}>{children}</View>;
}

/** 채워진 만큼 보여 주는 막대. 값은 옆의 글자가 말한다. */
export function Meter({ percent, quiet }: { percent: number; quiet?: boolean }) {
  return (
    <View aria-hidden style={p.meter}>
      <View style={[p.meterFill, quiet && p.meterQuiet, { width: `${percent}%` }]} />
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

/** 여러 화면이 같이 쓰는 글자·칸 모양. 간격은 붙은 것 4·6, 한 묶음 안 10, 묶음 사이 22. */
export const p = StyleSheet.create({
  whole: { flex: 1 },
  page: { gap: 26, paddingBottom: 36 },
  gap4: { gap: 4 },
  gap6: { gap: 6 },
  gap10: { gap: 10 },
  sections: { gap: 22 },
  fill: { flex: 1, minWidth: 0 },
  grow: { flexGrow: 1 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  entries: { columnGap: 28 },
  half: { flexGrow: 1, flexShrink: 1, flexBasis: 240, minWidth: 0 },
  wideHalf: { flexGrow: 1, flexShrink: 1, flexBasis: 280, minWidth: 0 },
  pair: { flexGrow: 1, flexShrink: 1, flexBasis: 130, minWidth: 0 },
  trio: { flexDirection: 'row', flexWrap: 'wrap', columnGap: 18 },
  unseen: { opacity: 0 },
  fillPrimary: { backgroundColor: color.primary, borderColor: color.primary },
  fillLove: { backgroundColor: color.love, borderColor: color.love },
  onPrimary: { color: '#fff' },
  primaryText: { color: color.primary },
  strong: { fontSize: 17, fontWeight: '700', color: color.text, letterSpacing: -0.3, lineHeight: 25 },
  small: { fontSize: 14, color: color.sub, lineHeight: 21 },
  center: { textAlign: 'center' },
  tall: { minHeight: 160 },
  card: { gap: 10 },
  hero: { gap: 14 },
  eyebrow: { fontSize: 14, fontWeight: '700', color: color.sub, lineHeight: 20 },
  leadTitle: { fontSize: 25, fontWeight: '800', color: color.text, letterSpacing: -0.9, lineHeight: 34 },
  leadLine: { gap: 2 },
  leadName: { fontWeight: '600' },
  shrinkText: { flexShrink: 1 },
  leadText: { fontSize: 16, color: color.sub, lineHeight: 25 },
  sectionHead: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', columnGap: 8 },
  sectionTitle: { fontSize: 20, fontWeight: '800', color: color.text, letterSpacing: -0.6, lineHeight: 28, flexShrink: 1 },
  split: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: 16, rowGap: 12 },
  splitText: { flexGrow: 999, flexShrink: 1, flexBasis: 290, minWidth: 0, gap: 6 },
  splitAct: { flexGrow: 1, flexShrink: 1, flexBasis: 260, minWidth: 0, gap: 6 },
  btn: { width: '100%', maxWidth: 440, alignSelf: 'center' },
  btnWide: { maxWidth: '100%' },
  btnText: { lineHeight: 22, textAlign: 'center' },
  link: { alignSelf: 'center', paddingVertical: 12, paddingHorizontal: 8, borderRadius: 10, maxWidth: '100%' },
  linkText: { fontSize: 15, fontWeight: '600', lineHeight: 20, textAlign: 'center', textDecorationLine: 'underline' },
  linkLeft: { alignSelf: 'flex-start', marginLeft: -8 },
  textLeft: { textAlign: 'left' },
  backBar: { flexDirection: 'row', alignItems: 'center', gap: 2, paddingHorizontal: 8, paddingVertical: 4 },
  back: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 22 },
  backText: { fontSize: 34, lineHeight: 38, color: color.text },
  backTitle: { flex: 1, minWidth: 0, fontSize: 17, fontWeight: '700', lineHeight: 24, color: color.text },
  backAlone: { paddingVertical: 10, paddingLeft: 12 },
  footRow: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'center', columnGap: 12 },
  footDanger: { marginTop: 8, paddingTop: 8, borderTopWidth: 1, borderTopColor: color.line },
  loading: { alignItems: 'center', gap: 8, paddingVertical: 24 },
  problem: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: 10, paddingVertical: 12, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1, borderColor: color.danger, backgroundColor: color.bg },
  problemText: { flexGrow: 1, flexShrink: 1, flexBasis: 170, minWidth: 0, fontSize: 15, color: color.danger, lineHeight: 21 },
  bang: { width: 20, height: 20, borderRadius: 10, backgroundColor: color.danger, alignItems: 'center', justifyContent: 'center' },
  bangText: { fontSize: 13, fontWeight: '700', color: '#fff', lineHeight: 18 },
  pill: { alignSelf: 'flex-start', fontSize: 13, fontWeight: '600', lineHeight: 18, paddingVertical: 2, paddingHorizontal: 8, borderRadius: 7, borderWidth: 1, borderColor: color.chip, backgroundColor: color.chip, overflow: 'hidden' },
  dashed: { borderStyle: 'dashed', borderColor: color.sub, backgroundColor: color.bg },
  pressCard: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  mini: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 11 },
  miniTitle: { fontSize: 15, fontWeight: '700', color: color.text, lineHeight: 22 },
  contact: { fontSize: 20, fontWeight: '700', color: color.text, lineHeight: 28 },
  tileTitle: { fontSize: 16, fontWeight: '700', color: color.text, lineHeight: 23 },
  mark: { width: 40, height: 40, borderRadius: 20, backgroundColor: color.chip, alignItems: 'center', justifyContent: 'center' },
  markText: { fontSize: 15, fontWeight: '700', color: color.primary, lineHeight: 20 },
  chevron: { fontSize: 20, color: color.sub, lineHeight: 22 },
  steps: { flexDirection: 'row' },
  step: { flex: 1, minWidth: 0, gap: 5 },
  stepTop: { flexDirection: 'row', alignItems: 'center' },
  stepLine: { flex: 1, height: 2, backgroundColor: color.line },
  dot: { width: 26, height: 26, borderRadius: 13, borderWidth: 1, borderColor: color.line, backgroundColor: color.bg, alignItems: 'center', justifyContent: 'center' },
  dotDone: { backgroundColor: color.chip, borderColor: color.chip },
  dotText: { fontSize: 12, fontWeight: '700', color: color.sub, lineHeight: 16 },
  stepText: { fontSize: 13, color: color.sub, textAlign: 'center', lineHeight: 18, paddingHorizontal: 2 },
  stepOn: { color: color.primary, fontWeight: '700' },
  fold: { borderBottomWidth: 1, borderColor: color.line },
  foldHead: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 15, borderRadius: 11 },
  foldTitle: { fontSize: 16, fontWeight: '600', color: color.text, lineHeight: 22 },
  foldMark: { fontSize: 22, color: color.sub, lineHeight: 24 },
  foldBody: { paddingBottom: 16, gap: 6 },
  option: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 14, paddingHorizontal: 14, borderRadius: 14, borderWidth: 1.5, borderColor: color.wash, backgroundColor: color.wash },
  optionOn: { borderColor: color.love, backgroundColor: color.petalSoft },
  optionText: { fontSize: 16, lineHeight: 23, color: color.text },
  box: { width: 22, height: 22, borderRadius: 7, borderWidth: 2, borderColor: color.sub, alignItems: 'center', justifyContent: 'center' },
  round: { borderRadius: 11 },
  check: { color: '#fff', fontSize: 12, fontWeight: '700', lineHeight: 14 },
  quote: { paddingVertical: 9, paddingHorizontal: 13, borderRadius: 14, borderBottomLeftRadius: 4, alignSelf: 'flex-start', backgroundColor: color.wash },
  codeBox: { backgroundColor: color.petalSoft, borderRadius: 16, paddingVertical: 18, paddingHorizontal: 8, alignItems: 'center' },
  code: { fontSize: 22, fontWeight: '700', letterSpacing: 2, color: color.text, textAlign: 'center', lineHeight: 30 },
  dotted: { flexDirection: 'row', gap: 7 },
  note: { backgroundColor: color.wash, borderRadius: 16, padding: 18, gap: 6 },
  meter: { height: 10, borderRadius: 5, backgroundColor: color.line, overflow: 'hidden' },
  meterQuiet: { backgroundColor: color.mute },
  meterFill: { height: 10, borderRadius: 5, backgroundColor: color.love },
});

const over = StyleSheet.create<Record<Feel, ViewStyle>>({ box: { opacity: 0.82 }, bare: { opacity: 0.7 }, fill: { opacity: 0.88 } });
const down = StyleSheet.create<Record<Feel, ViewStyle>>({ box: { opacity: 0.6 }, bare: { opacity: 0.5 }, fill: { opacity: 0.75 } });
