import { useState } from 'react';

import { api, unwrap, type Schemas } from '../api/client';
import { CAMPUSES, GENDERS } from '../labels';
import { useNav } from '../nav';
import { useAction, useLoad } from '../ui/hooks';
import {
  Button,
  Check,
  ConfirmButton,
  ErrorText,
  Field,
  Group,
  Hint,
  Loading,
  MultiChoice,
  Row,
  Screen,
} from '../ui/kit';

export type Settings = Schemas['MatchSettingsOut'];
type Gender = NonNullable<Settings['want_genders']>[number];

const digits = (t: string) => t.replace(/\D/g, '').slice(0, 2);

/** '만나고 싶은 사람' 입력 상태. 이상형 화면의 첫 탭이 쓴다. */
export function useSettingsForm(settings: Settings) {
  const [genders, setGenders] = useState<Gender[]>(settings.want_genders ?? []);
  const [ageMin, setAgeMin] = useState(settings.age_min ? String(settings.age_min) : '');
  const [ageMax, setAgeMax] = useState(settings.age_max ? String(settings.age_max) : '');
  const [campuses, setCampuses] = useState<string[]>(settings.match_campuses ?? []);
  const [excludeClass, setExcludeClass] = useState(settings.exclude_same_class ?? true);
  const [paused, setPaused] = useState(settings.paused ?? false);
  const body = {
    mode: settings.mode,
    paused,
    want_genders: genders,
    age_min: ageMin ? Number(ageMin) : null,
    age_max: ageMax ? Number(ageMax) : null,
    match_campuses: campuses,
    exclude_same_class: excludeClass,
  } as Schemas['MatchSettingsIn'];
  const saved = {
    mode: settings.mode,
    paused: settings.paused ?? false,
    want_genders: settings.want_genders ?? [],
    age_min: settings.age_min ?? null,
    age_max: settings.age_max ?? null,
    match_campuses: settings.match_campuses ?? [],
    exclude_same_class: settings.exclude_same_class ?? true,
  };
  return {
    body,
    changed: JSON.stringify(body) !== JSON.stringify(saved),
    joined: settings.mode === 'MATCHING',
    fields: { genders, setGenders, ageMin, setAgeMin, ageMax, setAgeMax, campuses, setCampuses },
    flags: { excludeClass, setExcludeClass, paused, setPaused },
    save: () => unwrap(api.PUT('/api/v1/me/match-settings', { body })),
  };
}

export function SettingsFields({ form, onLeave }: { form: ReturnType<typeof useSettingsForm>; onLeave: () => void }) {
  const f = form.fields;
  return (
    <>
      <Group label="성별" hint="매칭에 참여하려면 하나 이상 골라 주세요.">
        <MultiChoice options={GENDERS} value={f.genders} onChange={f.setGenders} />
      </Group>
      <Group label="나이" hint="비워 두면 상관없음이에요.">
        <Row>
          <Field
            label="최소"
            value={f.ageMin}
            onChangeText={t => f.setAgeMin(digits(t))}
            keyboardType="number-pad"
          />
          <Field
            label="최대"
            value={f.ageMax}
            onChangeText={t => f.setAgeMax(digits(t))}
            keyboardType="number-pad"
          />
        </Row>
      </Group>
      <Group label="캠퍼스" hint="고르지 않으면 모든 캠퍼스에서 추천해요.">
        <MultiChoice
          options={CAMPUSES as readonly (readonly [string, string])[]}
          value={f.campuses}
          onChange={f.setCampuses}
        />
      </Group>
      <Check
        label="같은 반 사람은 서로 안 보이게 하기"
        value={form.flags.excludeClass}
        onChange={form.flags.setExcludeClass}
      />
      {form.joined && (
        <>
          <Check
            label="잠시 쉬기 (추천에서 빠지고 매칭은 유지돼요)"
            value={form.flags.paused}
            onChange={form.flags.setPaused}
          />
          <ConfirmButton
            label="매칭 참여 끄기"
            question="추천에서 빠지고 새 추천도 받지 않아요. 나중에 다시 참여할 수 있어요."
            confirmLabel="끄기"
            onConfirm={onLeave}
          />
        </>
      )}
      <Hint>이 조건은 다른 사람에게 보이지 않아요.</Hint>
    </>
  );
}

/** 예전 단독 화면 (공용 App.tsx가 아직 이 경로를 갖고 있어 남겨 둔다). 메뉴에서는 이상형 화면의 탭으로 연다. */
export function MatchSettings() {
  const { data, error, reload } = useLoad(() => unwrap(api.GET('/api/v1/me/match-settings')));
  return data ? <SettingsScreen settings={data} /> : <Loading error={error} onRetry={reload} />;
}

function SettingsScreen({ settings }: { settings: Settings }) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const form = useSettingsForm(settings);
  const leave = () =>
    run(async () => {
      await unwrap(api.POST('/api/v1/me/matching/leave'));
      nav.home('tests');
    });
  return (
    <Screen
      title="만나고 싶은 사람"
      onBack={nav.back}
      footer={
        <>
          <ErrorText>{error}</ErrorText>
          <Button
            label="저장"
            disabled={busy || form.fields.genders.length === 0}
            onPress={() =>
              run(async () => {
                await form.save();
                nav.back();
              })
            }
          />
        </>
      }
    >
      <SettingsFields form={form} onLeave={leave} />
    </Screen>
  );
}
