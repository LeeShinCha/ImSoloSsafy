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

const load = () => unwrap(api.GET('/api/v1/me/match-settings'));
type Settings = Schemas['MatchSettingsOut'];
type Gender = NonNullable<Settings['want_genders']>[number];

export function MatchSettings() {
  const { data, error, reload } = useLoad(load);
  return data ? <SettingsForm settings={data} /> : <Loading error={error} onRetry={reload} />;
}

const digits = (t: string) => t.replace(/\D/g, '').slice(0, 2);

function SettingsForm({ settings }: { settings: Settings }) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const [genders, setGenders] = useState<Gender[]>(settings.want_genders ?? []);
  const [ageMin, setAgeMin] = useState(settings.age_min ? String(settings.age_min) : '');
  const [ageMax, setAgeMax] = useState(settings.age_max ? String(settings.age_max) : '');
  const [campuses, setCampuses] = useState<string[]>(settings.match_campuses ?? []);
  const [excludeClass, setExcludeClass] = useState(settings.exclude_same_class ?? true);
  const [paused, setPaused] = useState(settings.paused ?? false);
  const joined = settings.mode === 'MATCHING';

  const save = () =>
    run(async () => {
      await unwrap(
        api.PUT('/api/v1/me/match-settings', {
          body: {
            mode: settings.mode,
            paused,
            want_genders: genders,
            age_min: ageMin ? Number(ageMin) : null,
            age_max: ageMax ? Number(ageMax) : null,
            match_campuses: campuses,
            exclude_same_class: excludeClass,
          },
        }),
      );
      nav.back();
    });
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
          <Button label="저장" disabled={busy || genders.length === 0} onPress={save} />
        </>
      }
    >
      <Group label="성별">
        <MultiChoice options={GENDERS} value={genders} onChange={setGenders} />
      </Group>
      <Group label="나이" hint="비워 두면 상관없음이에요.">
        <Row>
          <Field
            label="최소"
            value={ageMin}
            onChangeText={t => setAgeMin(digits(t))}
            keyboardType="number-pad"
          />
          <Field
            label="최대"
            value={ageMax}
            onChangeText={t => setAgeMax(digits(t))}
            keyboardType="number-pad"
          />
        </Row>
      </Group>
      <Group label="캠퍼스" hint="고르지 않으면 모든 캠퍼스에서 추천해요.">
        <MultiChoice
          options={CAMPUSES as readonly (readonly [string, string])[]}
          value={campuses}
          onChange={setCampuses}
        />
      </Group>
      <Check label="같은 반 사람은 서로 안 보이게 하기" value={excludeClass} onChange={setExcludeClass} />
      {joined && (
        <>
          <Check label="잠시 쉬기 (추천에서 빠지고 매칭은 유지돼요)" value={paused} onChange={setPaused} />
          <ConfirmButton
            label="매칭 참여 끄기"
            question="추천에서 빠지고 새 추천도 받지 않아요. 나중에 다시 참여할 수 있어요."
            confirmLabel="끄기"
            onConfirm={leave}
          />
        </>
      )}
      <Hint>이 조건은 다른 사람에게 보이지 않아요.</Hint>
    </Screen>
  );
}
