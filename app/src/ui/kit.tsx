import { Children, useState, type ReactNode } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputProps,
} from 'react-native';

import { color } from './theme';

/** 목록 줄 끝의 꺾쇠. 글꼴에 없는 기호 대신 선 두 개로 그린다. */
export const Go = () => <View aria-hidden style={styles.go} />;

/** 제목 줄 + 스크롤 본문 + 아래 고정 버튼. */
export function Screen({
  title,
  onBack,
  footer,
  children,
}: {
  title: string;
  onBack?: () => void;
  footer?: ReactNode;
  children: ReactNode;
}) {
  return (
    <KeyboardAvoidingView style={styles.flex} behavior="height">
      <View style={styles.header}>
        {onBack && (
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="뒤로"
            onPress={onBack}
            style={styles.back}
          >
            <Text style={styles.backText}>‹</Text>
          </Pressable>
        )}
        <Text accessibilityRole="header" style={styles.headerText}>
          {title}
        </Text>
      </View>
      <ScrollView style={styles.flex} contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
        {children}
      </ScrollView>
      {footer && <View style={styles.footer}>{footer}</View>}
    </KeyboardAvoidingView>
  );
}

type Tone = 'primary' | 'plain' | 'like' | 'danger';

export function Button({
  label,
  onPress,
  tone = 'primary',
  disabled = false,
  grow = false,
}: {
  label: string;
  onPress: () => void;
  tone?: Tone;
  disabled?: boolean;
  grow?: boolean;
}) {
  const filled = tone === 'primary' || tone === 'like';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        grow && styles.flex,
        tone === 'primary' && styles.buttonPrimary,
        tone === 'like' && styles.buttonLike,
        tone === 'danger' && styles.buttonDanger,
        (disabled || pressed) && styles.dim,
      ]}
    >
      <Text style={[styles.buttonText, filled && styles.onFilled, tone === 'danger' && styles.dangerText]}>
        {label}
      </Text>
    </Pressable>
  );
}

/** 되돌리기 어려운 동작: 한 번 더 묻는다. */
export function ConfirmButton({
  label,
  question,
  confirmLabel,
  onConfirm,
  tone = 'danger',
}: {
  label: string;
  question: string;
  confirmLabel: string;
  onConfirm: () => void;
  tone?: Tone;
}) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return <Button label={label} tone={tone} onPress={() => setAsking(true)} />;
  }
  return (
    <Card>
      <Body>{question}</Body>
      <Row>
        <Button grow label="취소" tone="plain" onPress={() => setAsking(false)} />
        <Button
          grow
          label={confirmLabel}
          tone={tone}
          onPress={() => {
            setAsking(false);
            onConfirm();
          }}
        />
      </Row>
    </Card>
  );
}

export function Chip({
  label,
  selected,
  onPress,
  role = 'checkbox',
  big = false,
}: {
  label: string;
  selected: boolean;
  onPress: () => void;
  /** 한 화면에 질문 하나일 때 쓰는 큰 보기 */
  big?: boolean;
  role?: 'checkbox' | 'radio';
}) {
  return (
    <Pressable
      accessibilityRole={role}
      accessibilityLabel={label}
      accessibilityState={{ checked: selected }}
      onPress={onPress}
      style={[styles.chip, big && styles.chipBig, selected && styles.chipOn]}
    >
      <Text style={[styles.chipText, big && styles.chipTextBig, selected && styles.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

/** 하나만 고르기. allowNone이면 다시 눌러 해제할 수 있다. */
export function Choice<T extends string>({
  options,
  value,
  onChange,
  allowNone = false,
}: {
  options: readonly (readonly [T, string])[];
  value: T | null;
  onChange: (value: T | null) => void;
  allowNone?: boolean;
}) {
  return (
    <Row wrap>
      {options.map(([code, label]) => (
        <Chip
          key={code}
          role="radio"
          label={label}
          selected={value === code}
          onPress={() => onChange(allowNone && value === code ? null : code)}
        />
      ))}
    </Row>
  );
}

export function MultiChoice<T extends string | number>({
  options,
  value,
  onChange,
}: {
  options: readonly (readonly [T, string])[];
  value: T[];
  onChange: (value: T[]) => void;
}) {
  return (
    <Row wrap>
      {options.map(([code, label]) => (
        <Chip
          key={code}
          label={label}
          selected={value.includes(code)}
          onPress={() => onChange(value.includes(code) ? value.filter(v => v !== code) : [...value, code])}
        />
      ))}
    </Row>
  );
}

export function Check({
  label,
  value,
  onChange,
}: {
  label: string;
  value: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <Pressable
      accessibilityRole="checkbox"
      accessibilityLabel={label}
      accessibilityState={{ checked: value }}
      onPress={() => onChange(!value)}
      style={styles.check}
    >
      <View style={[styles.box, value && styles.boxOn]}>
        {value && <Text style={styles.boxMark}>✓</Text>}
      </View>
      <Text style={styles.checkText}>{label}</Text>
    </Pressable>
  );
}

export function Field({ label, hint, ...input }: { label: string; hint?: string } & TextInputProps) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={color.sub}
        {...input}
        style={[styles.input, input.multiline && styles.inputTall]}
      />
      {hint && <Hint>{hint}</Hint>}
    </View>
  );
}

export function Group({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      {hint && <Hint>{hint}</Hint>}
      {children}
    </View>
  );
}

export const Card = ({ children }: { children: ReactNode }) => <View style={styles.card}>{children}</View>;
export const Row = ({ children, wrap = false }: { children: ReactNode; wrap?: boolean }) => (
  <View style={[styles.row, wrap && styles.wrap]}>{children}</View>
);
/** 짧은 칸 여러 개를 한 줄에 같은 너비로. */
export const Halves = ({ children }: { children: ReactNode }) => (
  <View style={styles.row}>
    {Children.map(children, child => <View style={styles.half}>{child}</View>)}
  </View>
);
export const Title = ({ children }: { children: ReactNode }) => <Text style={styles.title}>{children}</Text>;
export const Body = ({ children }: { children: ReactNode }) => <Text style={styles.text}>{children}</Text>;
export const Hint = ({ children }: { children: ReactNode }) => <Text style={styles.hint}>{children}</Text>;

export function ErrorText({ children }: { children: ReactNode }) {
  return children ? (
    <Text accessibilityLiveRegion="polite" accessibilityRole="alert" style={styles.error}>
      {children}
    </Text>
  ) : null;
}

/** 목록 줄들을 띄우지 않고 붙여 놓는다. */
export const List = ({ children }: { children: ReactNode }) => <View>{children}</View>;

/** 목록·메뉴 한 줄. List 안에 넣는다. */
export function LinkRow({ label, value, onPress }: { label: string; value?: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={value ? `${label}, ${value}` : label}
      onPress={onPress}
      style={styles.link}
    >
      <Text style={styles.linkText}>{label}</Text>
      {value && <Text style={styles.linkValue}>{value}</Text>}
      <Go />
    </Pressable>
  );
}

/** 비율 막대. 색만으로 구분하지 않도록 숫자를 함께 쓴다. */
export function Bar({
  label,
  percent,
  strong = false,
}: {
  label: string;
  percent: number;
  strong?: boolean;
}) {
  return (
    <View accessible accessibilityLabel={`${label} ${percent}%`} style={styles.barRow}>
      <Text style={[styles.barLabel, strong && styles.barStrong]}>{label}</Text>
      <View style={styles.track}>
        <View style={[styles.fill, strong && styles.fillStrong, { width: `${Math.min(percent, 100)}%` }]} />
      </View>
      <Text style={[styles.barValue, strong && styles.barStrong]}>{percent}%</Text>
    </View>
  );
}

/** 불러오는 중·실패 화면. 실패하면 다시 시도할 수 있다. */
export function Loading({ error, onRetry }: { error: string | null; onRetry: () => void }) {
  return (
    <View style={styles.center}>
      {error ? (
        <>
          <ErrorText>{error}</ErrorText>
          <Button label="다시 시도" tone="plain" onPress={onRetry} />
        </>
      ) : (
        <ActivityIndicator accessibilityLabel="불러오는 중" color={color.primary} />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  flex: { flex: 1 },
  header: { minHeight: 56, flexDirection: 'row', alignItems: 'center', paddingHorizontal: 20 },
  back: { width: 44, height: 44, marginLeft: -14, alignItems: 'center', justifyContent: 'center' },
  backText: { fontSize: 34, lineHeight: 38, color: color.ink },
  headerText: { flex: 1, fontSize: 24, lineHeight: 32, fontWeight: '800', letterSpacing: -0.8, color: color.ink },
  body: { paddingHorizontal: 20, paddingTop: 4, paddingBottom: 40, gap: 16 },
  footer: { paddingHorizontal: 20, paddingVertical: 12, gap: 8, borderTopWidth: 1, borderColor: color.line },
  button: {
    minHeight: 54,
    borderRadius: 14,
    paddingHorizontal: 16,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: color.chip,
  },
  buttonPrimary: { backgroundColor: color.primary },
  buttonLike: { backgroundColor: color.like },
  buttonDanger: { minHeight: 48, backgroundColor: 'transparent' },
  dim: { opacity: 0.45 },
  buttonText: { fontSize: 17, fontWeight: '700', letterSpacing: -0.3, color: color.ink },
  onFilled: { color: '#FFFFFF' },
  dangerText: { fontSize: 15, fontWeight: '500', letterSpacing: 0, color: color.danger },
  chip: {
    minHeight: 44,
    justifyContent: 'center',
    paddingHorizontal: 15,
    borderRadius: 22,
    borderWidth: 1.5,
    borderColor: color.chip,
    backgroundColor: color.chip,
  },
  chipBig: { minHeight: 76, paddingVertical: 16, paddingHorizontal: 20, borderRadius: 22 },
  chipTextBig: { fontSize: 18, lineHeight: 26, fontWeight: '600' },
  chipOn: { borderColor: color.like, backgroundColor: color.likeSoft },
  chipText: { fontSize: 15, color: color.ink },
  chipTextOn: { color: color.likeText, fontWeight: '700' },
  check: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 44 },
  box: {
    width: 24,
    height: 24,
    borderRadius: 7,
    borderWidth: 2,
    borderColor: color.sub,
    alignItems: 'center',
    justifyContent: 'center',
  },
  boxOn: { backgroundColor: color.like, borderColor: color.like },
  boxMark: { color: '#FFFFFF', fontWeight: '700' },
  checkText: { flex: 1, fontSize: 15, lineHeight: 22, color: color.ink },
  field: { gap: 8, minWidth: 0 },
  half: { flex: 1, minWidth: 0 },
  label: { fontSize: 15, fontWeight: '600', color: color.ink },
  input: {
    minHeight: 52,
    borderRadius: 12,
    minWidth: 0,
    paddingHorizontal: 16,
    fontSize: 17,
    color: color.ink,
    backgroundColor: color.wash,
  },
  inputTall: { minHeight: 110, paddingVertical: 12, textAlignVertical: 'top' },
  // 묶음은 상자를 그리지 않고 위쪽 줄과 여백으로 나눈다
  card: { borderTopWidth: 1, borderColor: color.line, paddingTop: 18, paddingBottom: 6, gap: 10 },
  row: { flexDirection: 'row', gap: 8 },
  wrap: { flexWrap: 'wrap' },
  title: { fontSize: 19, lineHeight: 27, fontWeight: '800', letterSpacing: -0.5, color: color.ink },
  text: { fontSize: 16, lineHeight: 24, color: color.ink },
  hint: { fontSize: 14, lineHeight: 20, color: color.sub },
  error: { fontSize: 15, lineHeight: 22, color: color.danger },
  link: {
    minHeight: 56,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    borderBottomWidth: 1,
    borderColor: color.line,
  },
  linkText: { flex: 1, fontSize: 17, fontWeight: '600', color: color.ink },
  linkValue: { fontSize: 15, color: color.sub },
  go: { width: 9, height: 9, marginRight: 4, borderTopWidth: 2, borderRightWidth: 2, borderColor: color.mute, transform: [{ rotate: '45deg' }] },
  barRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  barLabel: { width: 92, fontSize: 14, color: color.ink },
  barStrong: { fontWeight: '700' },
  track: { flex: 1, height: 10, borderRadius: 5, backgroundColor: color.chip, overflow: 'hidden' },
  fill: { height: 10, borderRadius: 5, backgroundColor: color.mute },
  fillStrong: { backgroundColor: color.like },
  barValue: { width: 52, textAlign: 'right', fontSize: 14, color: color.ink },
  center: { flex: 1, minHeight: 200, alignItems: 'center', justifyContent: 'center', gap: 16 },
});
