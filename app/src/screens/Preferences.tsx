import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api, unwrap, type Schemas } from '../api/client';
import { labelOf, LEVELS } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, Choice, ErrorText, Hint, Loading, Screen, Title } from '../ui/kit';
import { color } from '../ui/theme';
import { SettingsFields, useSettingsForm } from './MatchSettings';

type Level = Schemas['PreferenceIO']['level'];

const load = async () => {
  const [factors, mine, settings] = await Promise.all([
    unwrap(api.GET('/api/v1/traits')),
    unwrap(api.GET('/api/v1/me/preferences')),
    unwrap(api.GET('/api/v1/me/match-settings')),
  ]);
  return { factors, mine, settings };
};
export type PreferenceTab = 'who' | 'traits';
const TABS: [PreferenceTab, string][] = [
  ['who', '만나고 싶은 사람'],
  ['traits', '원하는 특성'],
];
type Loaded = Awaited<ReturnType<typeof load>>;
const keyOf = (factor: string, value: string) => `${factor}/${value}`;

export function Preferences() {
  const { data, error, reload } = useLoad(load);
  return data ? <PreferencesForm {...data} /> : <Loading error={error} onRetry={reload} />;
}

/** 이상형: '만나고 싶은 사람'(성별·나이·캠퍼스·같은 반) + '원하는 특성'(5단계)을 한 화면에서 고르고 한 번에 저장. */
function PreferencesForm({ factors, mine, settings }: Loaded) {
  const nav = useNav();
  const route = nav.route;
  const [tab, setTab] = useState<PreferenceTab>(
    route.name === 'preferences' && route.tab ? route.tab : 'who',
  );
  const { busy, error, run, setError } = useAction();
  const who = useSettingsForm(settings);
  const savedLevels = Object.fromEntries(mine.map(p => [keyOf(p.factor, p.value_code), p.level]));
  const [levels, setLevels] = useState<Record<string, Level>>(savedLevels);
  const excluded = Object.values(levels).filter(l => l === 'EXCLUDE').length;
  const items = factors.flatMap(f =>
    f.options.flatMap(o => {
      const level = levels[keyOf(f.code, o.code)];
      return level && level !== 'NEUTRAL' ? [{ factor: f.code, value_code: o.code, level }] : [];
    }),
  );
  const levelsChanged =
    JSON.stringify(items) !==
    JSON.stringify(
      factors.flatMap(f =>
        f.options.flatMap(o => {
          const level = savedLevels[keyOf(f.code, o.code)];
          return level && level !== 'NEUTRAL' ? [{ factor: f.code, value_code: o.code, level }] : [];
        }),
      ),
    );
  const save = () => {
    if (who.changed && who.joined && who.fields.genders.length === 0) {
      setTab('who');
      setError('만나고 싶은 성별을 하나 이상 골라 주세요');
      return;
    }
    return run(async () => {
      if (who.changed) {
        await who.save();
      }
      if (levelsChanged) {
        await unwrap(api.PUT('/api/v1/me/preferences', { body: { items } }));
      }
      nav.back();
    });
  };
  const leave = () =>
    run(async () => {
      await unwrap(api.POST('/api/v1/me/matching/leave'));
      nav.home('tests');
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
      <Choice options={TABS} value={tab} onChange={v => v && setTab(v)} />
      {tab === 'who' ? (
        <SettingsFields form={who} onLeave={leave} />
      ) : (
        <>
          <Body>상대의 특성마다 어떤지 골라 주세요. 나만 볼 수 있어요.</Body>
          <Hint>
            ‘제외’를 고르면 그 사람과 나는 서로 추천에 나오지 않아요. 상대가 적지 않은 항목은 계산하지
            않아요.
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
        </>
      )}
      <Hint>두 탭 모두 저장 버튼 하나로 함께 저장돼요.</Hint>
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
