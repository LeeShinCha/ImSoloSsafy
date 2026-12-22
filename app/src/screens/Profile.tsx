import { useState } from 'react';

import { api, ApiError, unwrap, type Schemas } from '../api/client';
import {
  CAMPUSES,
  DATE_STYLES,
  labelOf,
  RELIGIONS,
  SNS_AUDIENCES,
  snsAudiences,
  snsVisibility,
} from '../labels';
import { useNav } from '../nav';
import { PhotoSection } from './Photos';
import { ConsentCard, loadConsents } from '../ui/ConsentCard';
import { useAction, useLoad } from '../ui/hooks';
import {
  Body,
  Button,
  Check,
  Choice,
  ErrorText,
  Field,
  Group,
  Hint,
  Loading,
  MultiChoice,
  Screen,
} from '../ui/kit';

type ProfileIn = Schemas['ProfileIn'];
type MyProfile = Schemas['MyProfileOut'];
type Interest = Schemas['InterestOut'];

const load = async () => {
  const [profile, interests, consents] = await Promise.all([
    unwrap(api.GET('/api/v1/me/profile')).catch(e => {
      if (e instanceof ApiError && e.code === 'PROFILE_NOT_FOUND') {
        return null; // 처음 만드는 사람
      }
      throw e;
    }),
    unwrap(api.GET('/api/v1/interests')),
    loadConsents(),
  ]);
  return { profile, interests, consents };
};

type ProfileProps = { onPrepared?: () => Promise<void>; onCancel?: () => void };

export function Profile({ onPrepared, onCancel }: ProfileProps) {
  const { data, error, reload } = useLoad(load);
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  return (
    <ProfileForm
      onPrepared={onPrepared}
      onCancel={onCancel}
      profile={data.profile}
      interests={data.interests}
      religionAgreed={data.consents.has('SENSITIVE_RELIGION')}
    />
  );
}

function ProfileForm({
  onPrepared,
  onCancel,
  profile,
  interests,
  religionAgreed,
}: ProfileProps & {
  profile: MyProfile | null;
  interests: Interest[];
  religionAgreed: boolean;
}) {
  const nav = useNav();
  const { busy, error, run } = useAction();
  const [bio, setBio] = useState(profile?.bio ?? '');
  const [hideCampus, setHideCampus] = useState(profile?.hide_campus ?? false);
  const [interestIds, setInterestIds] = useState<number[]>(profile?.interest_ids ?? []);
  const [mbti, setMbti] = useState(profile?.mbti ?? '');
  const [height, setHeight] = useState(profile?.height_cm ? String(profile.height_cm) : '');
  const [religion, setReligion] = useState<string | null>(profile?.religion ?? null);
  const [canReligion, setCanReligion] = useState(religionAgreed);
  const [sns, setSns] = useState(profile?.sns_handle ?? '');
  const [snsWho, setSnsWho] = useState<string[]>(snsAudiences(profile?.sns_visibility));
  const [dateStyles, setDateStyles] = useState<string[]>(profile?.date_styles ?? []);
  const [tags, setTags] = useState((profile?.hashtags ?? []).join(' '));

  const save = () =>
    run(async () => {
      await unwrap(
        api.PUT('/api/v1/me/profile', {
          body: {
            bio: bio.trim() || null,
            hide_campus: hideCampus,
            interest_ids: interestIds,
            mbti: mbti.trim().toUpperCase() || null,
            religion: (canReligion ? religion : null) as ProfileIn['religion'],
            height_cm: height ? Number(height) : null,
            sns_handle: sns.trim() || null,
            sns_visibility: snsVisibility(snsWho) as ProfileIn['sns_visibility'],
            date_styles: dateStyles,
            hashtags: tags
              .split(/[\s,]+/)
              .map(t => t.replace(/^#/, ''))
              .filter(Boolean),
          },
        }),
      );
      if (onPrepared) await onPrepared();
      else nav.back();
    });

  return (
    <Screen
      title={onPrepared ? '블라인드 소개팅 프로필' : '프로필'}
      onBack={onCancel ?? nav.back}
      footer={
        <>
          <ErrorText>{error}</ErrorText>
          <Button label={onPrepared ? "솔로로 저장하고 계속" : "저장"} disabled={busy} onPress={save} />
        </>
      }
    >
      {onPrepared && <Hint>솔로 회원만 참여할 수 있어요. 저장하면 연애 상태가 솔로로 설정돼요. 소개팅 대화에서는 프로필과 사진을 숨겨요.</Hint>}
      {profile && (
        <Body>
          {profile.name} · {labelOf(CAMPUSES, profile.campus)}
        </Body>
      )}
      <PhotoSection />
      <Field
        label="한 줄 소개"
        value={bio}
        onChangeText={setBio}
        multiline
        maxLength={300}
        hint={`${bio.length}/300 · 연락처는 쓸 수 없어요`}
      />
      <Group
        label="취미"
        hint="같은 취미가 있으면 추천 이유에 보여요. 매칭에 참여하려면 하나 이상 골라 주세요."
      >
        <MultiChoice
          options={interests.map(i => [i.id, i.name] as const)}
          value={interestIds}
          onChange={setInterestIds}
        />
      </Group>
      <Group label="좋아하는 데이트">
        <MultiChoice
          options={DATE_STYLES as readonly (readonly [string, string])[]}
          value={dateStyles}
          onChange={setDateStyles}
        />
      </Group>
      <Field
        label="해시태그"
        hint="띄어쓰기로 나눠 5개까지"
        value={tags}
        onChangeText={setTags}
        autoCapitalize="none"
      />
      <Field
        label="MBTI (선택)"
        value={mbti}
        onChangeText={setMbti}
        maxLength={4}
        autoCapitalize="characters"
      />
      <Field
        label="키 (선택, cm)"
        value={height}
        onChangeText={t => setHeight(t.replace(/\D/g, '').slice(0, 3))}
        keyboardType="number-pad"
      />
      <Group label="종교 (선택)">
        {canReligion ? (
          <Choice
            options={RELIGIONS as readonly (readonly [string, string])[]}
            allowNone
            value={religion}
            onChange={setReligion}
          />
        ) : (
          <ConsentCard
            kind="SENSITIVE_RELIGION"
            text="종교는 민감정보라서 따로 동의를 받아요. 적으면 추천 카드에 보이고, 동의를 거두면 바로 지워져요."
            onAgreed={() => setCanReligion(true)}
          />
        )}
      </Group>
      <Field
        label="SNS 아이디 (선택)"
        value={sns}
        onChangeText={setSns}
        autoCapitalize="none"
        maxLength={60}
      />
      <Group
        label="SNS를 보여 줄 사람"
        hint="둘 다 고를 수 있어요. 아무것도 안 고르면 아무에게도 보이지 않아요."
      >
        <MultiChoice
          options={SNS_AUDIENCES as readonly (readonly [string, string])[]}
          value={snsWho}
          onChange={setSnsWho}
        />
      </Group>
      <Check label="추천 카드에서 내 캠퍼스 숨기기" value={hideCampus} onChange={setHideCampus} />
      <Hint>이름과 나이는 카드에 보이고, 반과 이메일은 보이지 않아요.</Hint>
    </Screen>
  );
}
