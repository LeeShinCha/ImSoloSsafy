import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api, unwrap, type Schemas } from '../api/client';
import { labelOf, LEVELS } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, ErrorText, Hint, Loading, Screen, Title } from '../ui/kit';
import { color } from '../ui/theme';

type Level = Schemas['PreferenceIO']['level'];

const load = async () => {
  const [factors, mine] = await Promise.all([
    unwrap(api.GET('/api/v1/traits')),
    unwrap(api.GET('/api/v1/me/preferences')),
  ]);
  return { factors, mine };
};
type Loaded = Awaited<ReturnType<typeof load>>;
const keyOf = (factor: string, value: string) => `${factor}/${value}`;

export function Preferences() {
  const { data, error, reload } = useLoad(load);
  return data ? <PreferencesForm {...data} /> : <Loading error={error} onRetry={reload} />;
}

function PreferencesForm({ factors, mine }: Loaded) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const [levels, setLevels] = useState<Record<string, Level>>(
    Object.fromEntries(mine.map(p => [keyOf(p.factor, p.value_code), p.level])),
  );
  const excluded = Object.values(levels).filter(l => l === 'EXCLUDE').length;
  const save = () =>
    run(async () => {
      const items = factors.flatMap(f =>
        f.options.flatMap(o => {
          const level = levels[keyOf(f.code, o.code)];
          return level && level !== 'NEUTRAL' ? [{ factor: f.code, value_code: o.code, level }] : [];
        }),
      );
      await unwrap(api.PUT('/api/v1/me/preferences', { body: { items } }));
      nav.back();
    });
  return (
    <Screen
      title="이상형"
      onBack={nav.back}
      footer={
        <>
          {excluded > 0 && <Hint>제외를 {excluded}개 골랐어요. 많이 고르면 추천이 크게 줄어요.</Hint>}
          <ErrorText>{error}</ErrorText>
          <Button label="저장" disabled={busy} onPress={save} />
        </>
      }
    >
      <Body>상대의 특성마다 어떤지 골라 주세요. 나만 볼 수 있어요.</Body>
      <Hint>
        ‘제외’를 고르면 그 사람과 나는 서로 추천에 나오지 않아요. 상대가 적지 않은 항목은 계산하지 않아요.
      </Hint>
      {factors.map(f => (
        <Card key={f.code}>
          <Title>{f.label}</Title>
          {f.options.map(o => (
            <LevelRow
              key={o.code}
              name={`${f.label} ${o.label}`}
              label={o.label}
              value={levels[keyOf(f.code, o.code)] ?? 'NEUTRAL'}
              onChange={level => setLevels({ ...levels, [keyOf(f.code, o.code)]: level })}
            />
          ))}
        </Card>
      ))}
    </Screen>
  );
}

/** 선호 – 괜찮음 – 상관없음 – 비선호 – 제외를 한 줄에서 고른다. */
function LevelRow({
  name,
  label,
  value,
  onChange,
}: {
  name: string;
  label: string;
  value: Level;
  onChange: (level: Level) => void;
}) {
  return (
    <View style={styles.row}>
      <View style={styles.head}>
        <Text style={styles.option}>{label}</Text>
        <Text style={[styles.current, value === 'EXCLUDE' && styles.exclude]}>{labelOf(LEVELS, value)}</Text>
      </View>
      <View accessibilityRole="radiogroup" style={styles.steps}>
        {LEVELS.map(([code, text]) => {
          const on = value === code;
          return (
            <Pressable
              key={code}
              accessibilityRole="radio"
              accessibilityLabel={`${name}: ${text}`}
              accessibilityState={{ checked: on }}
              onPress={() => onChange(code)}
              style={[styles.step, on && styles.stepOn, on && code === 'EXCLUDE' && styles.stepExclude]}
            >
              <Text style={[styles.stepText, on && styles.stepTextOn]}>{text}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { gap: 6, paddingVertical: 4 },
  head: { flexDirection: 'row', justifyContent: 'space-between' },
  option: { fontSize: 16, color: color.ink },
  current: { fontSize: 14, color: color.sub },
  exclude: { color: color.danger, fontWeight: '700' },
  steps: { flexDirection: 'row', borderRadius: 10, backgroundColor: color.bg, padding: 3 },
  step: { flex: 1, minHeight: 44, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  stepOn: { backgroundColor: color.primary },
  stepExclude: { backgroundColor: color.danger },
  stepText: { fontSize: 13, color: color.sub },
  stepTextOn: { color: '#FFFFFF', fontWeight: '700' },
});
