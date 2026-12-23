import { api, unwrap } from '../api/client';
import { useNav, type Route } from '../nav';
import { ConsentCard } from '../ui/ConsentCard';
import { useAction, useLoad } from '../ui/hooks';
import { Body, Button, Card, ErrorText, Hint, LinkRow, Loading, Screen, Title } from '../ui/kit';

const load = () => unwrap(api.GET('/api/v1/me/match-settings'));

type Step = { label: string; route?: Route; wait?: string };

/** 서버가 알려 준 부족한 항목 하나를 할 일로 바꾼다. */
export function stepFor(code: string): Step {
  if (code === 'TRAIT_EXTRA') {
    return { label: '흡연·음주 외 내 특성 한 가지 더 선택하기', route: { name: 'traits' } };
  }
  if (code.startsWith('TRAIT_')) {
    return { label: '흡연·음주 알려 주기', route: { name: 'traits' } };
  }
  const steps: Record<string, Step> = {
    ADULT: { label: '성인 확인', wait: '연애 매칭은 연 나이 19세부터 참여할 수 있어요.' },
    WANT_GENDERS: { label: '만나고 싶은 사람 정하기', route: { name: 'preferences', tab: 'who' } },
    PROFILE: { label: '프로필 만들기', route: { name: 'profile' } },
    INTERESTS: { label: '취미 고르기', route: { name: 'profile' } },
    SECOND_PHOTO: { label: '승인된 사진이 두 장 필요해요', route: { name: 'profile' } },
    PRIMARY_PHOTO: { label: '사진 올리기', route: { name: 'profile' } },
    PHOTO_REVIEW: { label: '사진 확인', wait: '운영자가 사진을 확인하고 있어요. 승인되면 참여할 수 있어요.' },
    VALUES: { label: '가치관 테스트 완료하기', route: { name: 'valueTest' } },
    LOVE_LANGUAGE: { label: '사랑의 언어 테스트', route: { name: 'loveTest', perspective: 'RECEIVE' } },
  };
  return steps[code] ?? { label: code, wait: '이 항목이 더 필요해요.' };
}

export function Join() {
  const nav = useNav();
  const { data, error, reload } = useLoad(load);
  const action = useAction();
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const needsConsent = data.missing.includes('DATING_ADULT_CONSENT');
  const steps = new Map(
    data.missing
      .filter(m => m !== 'DATING_ADULT_CONSENT')
      .map(m => {
        const step = stepFor(m);
        return [step.label, step];
      }),
  );
  const ready = data.missing.length === 0;
  const join = () =>
    action.run(async () => {
      await unwrap(
        api.PUT('/api/v1/me/match-settings', {
          body: {
            mode: 'MATCHING',
            paused: false,
            want_genders: data.want_genders,
            age_min: data.age_min,
            age_max: data.age_max,
            match_campuses: data.match_campuses,
            exclude_same_class: data.exclude_same_class,
          },
        }),
      );
      nav.home('feed');
    });
  return (
    <Screen
      title="매칭 참여"
      onBack={nav.back}
      footer={
        <>
          <ErrorText>{action.error}</ErrorText>
          <Button label="참여 시작" disabled={!ready || action.busy} onPress={join} />
        </>
      }
    >
      <Body>참여하면 추천 카드에 실명, 나이, 사진과 공개한 프로필이 보여요. 언제든 끌 수 있어요.</Body>
      {needsConsent && !data.missing.includes('ADULT') && (
        <ConsentCard
          kind="DATING_ADULT"
          text="성인이며, 내 프로필을 다른 참여자에게 보여 주고 추천받는 데 동의해요."
          onAgreed={reload}
        />
      )}
      {[...steps.values()].map(step =>
        step.route ? (
          <LinkRow
            key={step.label}
            label={step.label}
            value="하러 가기"
            onPress={() => nav.push(step.route as Route)}
          />
        ) : (
          <Card key={step.label}>
            <Title>{step.label}</Title>
            <Hint>{step.wait}</Hint>
          </Card>
        ),
      )}
      {ready && <Title>준비가 끝났어요.</Title>}
    </Screen>
  );
}
