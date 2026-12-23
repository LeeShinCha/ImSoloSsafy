// 공통 UI 조각. 색 규칙: 분홍(love·petal)은 내 마음과 내가 고른 것에만, 앞으로 가는 버튼과 보기 바꾸기는 먹색. 웹의 web/src/style.css 와 같은 값이다.
import { ReactNode } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, TextInputProps, View } from 'react-native';

export const color = {
  primary: '#17181C',
  text: '#17181C',
  sub: '#5B5F69',
  line: '#E9EAEE',
  bg: '#FFFFFF',
  chip: '#EFF0F3',
  wash: '#F4F5F7',
  love: '#D61F5C',
  loveText: '#AD1147',
  mute: '#A7ABB5',
  petal: '#FFC4D4',
  petalSoft: '#FFEDF2',
  leaf: '#17704C',
  leafSoft: '#E3F4EA',
  danger: '#B42318',
  warn: '#A85200',
};

export function Button({ title, onPress, kind = 'primary', disabled, testID }: {
  title: string; onPress: () => void; kind?: 'primary' | 'ghost' | 'danger' | 'love' | 'quiet'; disabled?: boolean; testID?: string;
}) {
  const filled = kind === 'primary' || kind === 'danger' || kind === 'love';
  return (
    <Pressable
      accessibilityRole="button"
      testID={testID}
      disabled={disabled}
      onPress={onPress}
      style={[s.btn, kind === 'primary' && s.btnPrimary, kind === 'danger' && s.btnDanger, kind === 'love' && s.btnLove, kind === 'quiet' && s.btnQuiet, disabled && s.disabled]}>
      <Text style={[s.btnText, filled && s.btnTextOn, kind === 'quiet' && s.btnTextQuiet]}>{title}</Text>
    </Pressable>
  );
}

/** 고르는 칩. 내 답이면 분홍, 목록을 걸러 보는 것(view)이면 먹색으로 켜진다. */
export function Chip({ label, selected, onPress, testID, view }: { label: string; selected?: boolean; onPress?: () => void; testID?: string; view?: boolean }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: !!selected }}
      {...({ 'aria-pressed': !!selected } as object)}
      testID={testID}
      onPress={onPress}
      style={[s.chip, selected && (view ? s.chipView : s.chipOn)]}>
      <Text style={[s.chipText, selected && (view ? s.chipTextView : s.chipTextOn)]}>{label}</Text>
    </Pressable>
  );
}

/** 화면 안에서 갈래를 바꾸는 밑줄 탭. 읽기 프로그램에서 아래쪽 메뉴의 '탭'과 섞이지 않게 버튼으로 알린다. */
export function Tabs<K extends string>({ items, value, onChange, prefix = 'tab' }: {
  items: readonly (readonly [K, string])[]; value: K; onChange: (key: K) => void; prefix?: string;
}) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} style={s.tabs} contentContainerStyle={s.tabsRow}>
      {items.map(([key, name]) => (
        <Pressable key={key} accessibilityRole="button" aria-pressed={value === key} accessibilityState={{ selected: value === key }} testID={`${prefix}-${key}`} onPress={() => onChange(key)}
          style={[s.tab, value === key && s.tabOn]}>
          <Text style={[s.tabText, value === key && s.tabTextOn]}>{name}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

/** 접고 펴는 자리의 꺾쇠. 글꼴에 없는 기호 대신 선 두 개로 그린다. */
export function Chevron({ open }: { open?: boolean }) {
  return <View aria-hidden style={[s.chevron, open && s.chevronOpen]} />;
}

/** 켜고 끄기. 켠 것은 분홍. activeThumbColor 는 웹에서만 쓰는 값이라 따로 넣는다. */
export function Toggle({ label, value, onChange, testID }: { label: string; value: boolean; onChange: (on: boolean) => void; testID?: string }) {
  return (
    <Switch accessibilityLabel={label} value={value} onValueChange={onChange} testID={testID} style={s.toggle}
      trackColor={{ false: color.mute, true: color.love }} thumbColor="#fff" {...{ activeThumbColor: '#fff' }} />
  );
}

export function Field({ label, hint, ...props }: TextInputProps & { label: string; hint?: string }) {
  return (
    <View style={s.field}>
      <Text style={s.label}>{label}</Text>
      <TextInput accessibilityLabel={label} style={[s.input, props.multiline && s.multi]} placeholderTextColor={color.sub} {...props} />
      {hint ? <Text style={s.hint}>{hint}</Text> : null}
    </View>
  );
}

export function Card({ children, onPress, testID }: { children: ReactNode; onPress?: () => void; testID?: string }) {
  return onPress ? (
    <Pressable testID={testID} onPress={onPress} style={s.card}>{children}</Pressable>
  ) : (
    <View testID={testID} style={s.card}>{children}</View>
  );
}

export function Loading() {
  return <ActivityIndicator style={s.loading} />;
}

export function ErrorText({ message }: { message?: string | null }) {
  return message ? <Text testID="error" style={s.error}>{message}</Text> : null;
}

export function Empty({ text }: { text: string }) {
  return <Text style={s.empty}>{text}</Text>;
}

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: color.bg },
  pad: { padding: 20, gap: 14 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  h1: { fontSize: 22, fontWeight: '800', color: color.text, letterSpacing: -0.6, lineHeight: 30 },
  h2: { fontSize: 17, fontWeight: '700', color: color.text, letterSpacing: -0.3, lineHeight: 24 },
  body: { fontSize: 16, color: color.text, lineHeight: 25 },
  sub: { fontSize: 14, color: color.sub, lineHeight: 20 },
  btn: { paddingVertical: 14, paddingHorizontal: 18, borderRadius: 14, alignItems: 'center', backgroundColor: color.chip },
  btnPrimary: { backgroundColor: color.primary },
  btnDanger: { backgroundColor: color.danger },
  btnLove: { backgroundColor: color.love },
  btnQuiet: { backgroundColor: 'transparent', paddingHorizontal: 8, paddingVertical: 11 },
  btnText: { fontSize: 16, fontWeight: '700', color: color.text, lineHeight: 22, textAlign: 'center' },
  btnTextOn: { color: '#fff' },
  btnTextQuiet: { fontSize: 15, fontWeight: '500', color: color.sub },
  disabled: { opacity: 0.4 },
  chip: { paddingVertical: 11, paddingHorizontal: 15, borderRadius: 22, borderWidth: 1.5, borderColor: color.chip, backgroundColor: color.chip },
  chipOn: { borderColor: color.love, backgroundColor: color.petalSoft },
  chipView: { borderColor: color.primary, backgroundColor: color.primary },
  chipText: { fontSize: 15, color: color.text, lineHeight: 21 },
  chipTextOn: { color: color.loveText, fontWeight: '700' },
  chipTextView: { color: '#fff', fontWeight: '700' },
  toggle: { width: 52, height: 28 },
  tabs: { flexGrow: 0, flexShrink: 0, borderBottomWidth: 1, borderBottomColor: color.line },
  tabsRow: { gap: 22, paddingHorizontal: 20 },
  tab: { paddingVertical: 12, marginBottom: -1, borderRadius: 0, borderBottomWidth: 2, borderBottomColor: 'transparent' },
  tabOn: { borderBottomColor: color.text },
  tabText: { fontSize: 16, fontWeight: '600', color: color.sub, lineHeight: 24 },
  tabTextOn: { fontWeight: '800', color: color.text },
  chevron: { width: 9, height: 9, marginTop: -5, marginHorizontal: 5, borderRightWidth: 2, borderBottomWidth: 2, borderColor: color.sub, transform: [{ rotate: '45deg' }] },
  chevronOpen: { marginTop: 5, transform: [{ rotate: '225deg' }] },
  field: { gap: 8 },
  label: { fontSize: 15, fontWeight: '700', color: color.text },
  input: { borderRadius: 12, paddingVertical: 13, paddingHorizontal: 14, fontSize: 16, color: color.text, backgroundColor: color.wash },
  multi: { minHeight: 96, textAlignVertical: 'top' },
  hint: { fontSize: 13, color: color.sub, lineHeight: 19 },
  // 칸은 상자를 그리지 않고 위쪽 줄로 나눈다
  card: { paddingVertical: 18, borderRadius: 0, borderTopWidth: 1, borderColor: color.line, gap: 6, backgroundColor: color.bg },
  loading: { marginTop: 32 },
  error: { color: color.danger, fontSize: 14 },
  empty: { color: color.sub, fontSize: 15, lineHeight: 23, textAlign: 'center', marginVertical: 32 },
});
