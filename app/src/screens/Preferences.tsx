import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { api, unwrap, type Schemas } from '../api/client';
import { allPicks, allRows, excludedCount, ruleOf, type Pick } from '../idealRules';
import { labelOf, LEVELS } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, Choice, ErrorText, Hint, Loading, MultiChoice, Screen, Title } from '../ui/kit';
import { color } from '../ui/theme';
import { ConsentCard, loadConsents, type ConsentKind } from '../ui/ConsentCard';
import { SettingsFields, useSettingsForm } from './MatchSettings';

type Level = Schemas['PreferenceIO']['level'];

const load = async () => {
  const [factors, mine, settings] = await Promise.all([
    unwrap(api.GET('/api/v1/traits')),
    unwrap(api.GET('/api/v1/me/preferences')),
    unwrap(api.GET('/api/v1/me/match-settings')),
  ]);
  return { factors, mine, settings, consents: await loadConsents() };
};
export type PreferenceTab = 'who' | 'traits';
const TABS: [PreferenceTab, string][] = [
  ['who', '만나고 싶은 사람'],
  ['traits', '원하는 특성'],
];
type Loaded = Awaited<ReturnType<typeof load>>;
type Factor = Loaded['factors'][number];
const ANY = '__ANY__';

export function Preferences() {
  const { data, error, reload } = useLoad(load);
  return data ? <PreferencesForm {...data} /> : <Loading error={error} onRetry={reload} />;
}

/** 이상형: '만나고 싶은 사람'(성별·나이·캠퍼스·같은 반) + '원하는 특성'(5단계)을 한 화면에서 고르고 한 번에 저장. */
function PreferencesForm({ factors, mine, settings, consents }: Loaded) {
  const nav = useNav();
  const route = nav.route;
  const [tab, setTab] = useState<PreferenceTab>(
    route.name === 'preferences' && route.tab ? route.tab : 'who',
  );
  const { busy, error, run, setError } = useAction();
  const who = useSettingsForm(settings);
  const saved = allPicks(factors, mine);
  const [picks, setPicks] = useState<Record<string, Pick>>(saved);
  const [agreed, setAgreed] = useState<Set<string>>(consents);
  const excluded = excludedCount(picks);
  const items = allRows(factors, picks);
  const levelsChanged = JSON.stringify(items) !== JSON.stringify(allRows(factors, saved));
  const pick = (factor: string, value: Pick) => setPicks({ ...picks, [factor]: value });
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
          <Body>특성마다 하나씩 골라 주세요. 나만 볼 수 있어요.</Body>
          <Hint>
            ‘제외’를 고르면 그 사람과 나는 서로 추천에 나오지 않아요. 상대가 적지 않은 항목은 계산하지 않아요.
          </Hint>
          {factors.map(f => (
            <Card key={f.code}>
              <Title>{f.label}</Title>
              {f.needs_consent && !agreed.has(f.needs_consent) ? (
                <ConsentCard
                  kind={f.needs_consent as ConsentKind}
                  text={`${f.label}은 따로 동의를 받아요. 동의를 거두면 바로 지워져요.`}
                  onAgreed={() => setAgreed(new Set([...agreed, f.needs_consent as string]))}
                />
              ) : (
                <FactorPick factor={f} value={picks[f.code] ?? null} onChange={v => pick(f.code, v)} />
              )}
            </Card>
          ))}
        </>
      )}
      <Hint>두 탭 모두 저장 버튼 하나로 함께 저장돼요.</Hint>
    </Screen>
  );
}

/** 특성 하나를 고른다: 5단계 / 원하는 값 하나 / 원하는 값 여러 개 (idealRules). */
function FactorPick({
  factor,
  value,
  onChange,
}: {
  factor: Factor;
  value: Pick;
  onChange: (v: Pick) => void;
}) {
  const codes = factor.options.map(o => o.code);
  const rule = ruleOf(factor.code, codes);
  const options = factor.options.map(o => [o.code, o.label] as const);
  if (rule.kind === 'level') {
    return (
      <LevelRow
        name={factor.label}
        label="이 특성이 있는 사람"
        value={(value as Level | null) ?? 'NEUTRAL'}
        onChange={onChange}
      />
    );
  }
  if (rule.kind === 'one') {
    const list = rule.any ? [...options, [ANY, '상관없음'] as const] : options;
    return (
      <Choice
        options={list}
        value={typeof value === 'string' ? value : rule.any ? ANY : null}
        allowNone
        onChange={v => onChange(v && v !== ANY ? v : null)}
      />
    );
  }
  const chosen = Array.isArray(value) ? value : [];
  return (
    <>
      <MultiChoice
        options={[...options, [ANY, '상관없음'] as const]}
        value={chosen.length ? chosen : [ANY]}
        onChange={next => {
          const added = next.find(c => !chosen.includes(c) && !(chosen.length === 0 && c === ANY));
          onChange(added === ANY ? [] : next.filter(c => c !== ANY));
        }}
      />
      <Hint>여러 개 고를 수 있어요.</Hint>
    </>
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
  steps: {
    flexDirection: 'row',
    borderRadius: 10,
    backgroundColor: color.bg,
    padding: 3,
  },
  step: {
    flex: 1,
    minHeight: 44,
    borderRadius: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepOn: { backgroundColor: color.primary },
  stepExclude: { backgroundColor: color.danger },
  stepText: { fontSize: 13, color: color.sub },
  stepTextOn: { color: '#FFFFFF', fontWeight: '700' },
});
