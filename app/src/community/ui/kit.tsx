// 공통 UI 조각
import { ReactNode } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, TextInputProps, View } from 'react-native';

export const color = {
  primary: '#3B5BDB',
  text: '#1F2328',
  sub: '#656D76',
  line: '#E5E7EB',
  bg: '#FFFFFF',
  chip: '#F1F3F5',
  danger: '#C92A2A',
  warn: '#E67700',
};

export function Button({ title, onPress, kind = 'primary', disabled, testID }: {
  title: string; onPress: () => void; kind?: 'primary' | 'ghost' | 'danger'; disabled?: boolean; testID?: string;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      testID={testID}
      disabled={disabled}
      onPress={onPress}
      style={[s.btn, kind === 'primary' && s.btnPrimary, kind === 'danger' && s.btnDanger, disabled && s.disabled]}>
      <Text style={[s.btnText, kind !== 'ghost' && s.btnTextOn]}>{title}</Text>
    </Pressable>
  );
}

export function Chip({ label, selected, onPress, testID }: { label: string; selected?: boolean; onPress?: () => void; testID?: string }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected: !!selected }}
      testID={testID}
      onPress={onPress}
      style={[s.chip, selected && s.chipOn]}>
      <Text style={[s.chipText, selected && s.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

export function Field({ label, hint, ...props }: TextInputProps & { label: string; hint?: string }) {
  return (
    <View style={s.field}>
      <Text style={s.label}>{label}</Text>
      <TextInput style={[s.input, props.multiline && s.multi]} placeholderTextColor={color.sub} {...props} />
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
  pad: { padding: 16, gap: 12 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  h1: { fontSize: 20, fontWeight: '700', color: color.text },
  h2: { fontSize: 16, fontWeight: '600', color: color.text },
  body: { fontSize: 15, color: color.text, lineHeight: 21 },
  sub: { fontSize: 13, color: color.sub },
  btn: { paddingVertical: 12, paddingHorizontal: 16, borderRadius: 10, alignItems: 'center', borderWidth: 1, borderColor: color.line },
  btnPrimary: { backgroundColor: color.primary, borderColor: color.primary },
  btnDanger: { backgroundColor: color.danger, borderColor: color.danger },
  btnText: { fontSize: 15, fontWeight: '600', color: color.text },
  btnTextOn: { color: '#fff' },
  disabled: { opacity: 0.4 },
  chip: { paddingVertical: 6, paddingHorizontal: 12, borderRadius: 16, backgroundColor: color.chip },
  chipOn: { backgroundColor: color.primary },
  chipText: { fontSize: 14, color: color.text },
  chipTextOn: { color: '#fff' },
  field: { gap: 6 },
  label: { fontSize: 14, fontWeight: '600', color: color.text },
  input: { borderWidth: 1, borderColor: color.line, borderRadius: 10, padding: 12, fontSize: 15, color: color.text },
  multi: { minHeight: 96, textAlignVertical: 'top' },
  hint: { fontSize: 12, color: color.sub },
  card: { padding: 14, borderRadius: 12, borderWidth: 1, borderColor: color.line, gap: 6, backgroundColor: color.bg },
  loading: { marginTop: 32 },
  error: { color: color.danger, fontSize: 14 },
  empty: { color: color.sub, textAlign: 'center', marginTop: 32 },
});
