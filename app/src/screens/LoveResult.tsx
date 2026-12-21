import { useState } from 'react';

import { api, unwrap, type Schemas } from '../api/client';
import { DISCLAIMER, LOVE_TYPES } from '../content/loveTypes';
import { GENDERS } from '../labels';
import { useNav } from '../nav';
import { CharacterCard } from '../ui/CharacterCard';
import { CharacterBook, CharacterDetail } from './CharacterBook';
import { useLoad } from '../ui/hooks';
import { Bar, Body, Button, Card, Hint, LinkRow, Loading, Screen, Title } from '../ui/kit';

const load = async () => {
  const [results, stats] = await Promise.all([
    unwrap(api.GET('/api/v1/assessments/love-language/me')),
    unwrap(api.GET('/api/v1/stats/overview')),
  ]);
  return { results, stats };
};

function Scores({ result }: { result: Schemas['LoveLanguageResultOut'] }) {
  return (
    <Card>
      <Title>{result.perspective === 'RECEIVE' ? '받고 싶은 방식' : '표현하는 방식'}</Title>
      {Object.entries(result.ratios)
        .map(([axis, ratio]) => [axis.toUpperCase(), ratio] as const) // 점수 이름은 소문자(words), 유형은 대문자(WORDS)
        .sort((a, b) => b[1] - a[1])
        .map(([type, ratio]) => (
          <Bar
            key={type}
            label={LOVE_TYPES[type]?.label ?? type}
            percent={ratio}
            strong={result.primary_types.includes(type)}
          />
        ))}
    </Card>
  );
}

/** 잘 맞는 유형과 맞춰 가면 좋은 유형 (주 대표 유형 기준). */
function Fit({ type }: { type: string }) {
  const mine = LOVE_TYPES[type];
  return (
    <Card>
      <Title>{mine.label} 유형과 잘 맞는 유형</Title>
      <Body>같은 {mine.label} 유형끼리는 마음이 쉽게 전해져요.</Body>
      <Body>{mine.good.map(t => LOVE_TYPES[t].label).join(', ')} 유형과도 잘 어울려요.</Body>
      <Title>맞춰 가면 좋은 유형</Title>
      {mine.adjust.map(t => (
        <Body key={t}>
          {LOVE_TYPES[t].label}: {LOVE_TYPES[t].tip}
        </Body>
      ))}
    </Card>
  );
}

/** 결과 화면 안의 작은 이동: 결과 → 도감 → 캐릭터 상세. 상세에서 뒤로 가면 직전 화면으로. */
type View = { kind: 'result' } | { kind: 'book' } | { kind: 'detail'; code: string; from: View };

export function LoveResult() {
  const nav = useNav();
  const startInBook = nav.route.name === 'loveResult' && nav.route.view === 'book';
  const [view, setView] = useState<View>(startInBook ? { kind: 'book' } : { kind: 'result' });
  const { data, error, reload } = useLoad(load);
  const open = (code: string) => setView(v => ({ kind: 'detail', code, from: v.kind === 'detail' ? v.from : v }));
  if (view.kind === 'book') {
    return <CharacterBook onBack={startInBook ? nav.back : () => setView({ kind: 'result' })} onOpen={open} />;
  }
  if (view.kind === 'detail') {
    return <CharacterDetail code={view.code} onBack={() => setView(view.from)} onOpen={open} />;
  }
  if (!data) {
    return <Loading error={error} onRetry={reload} />;
  }
  const { results, stats } = data;
  const main = results.find(r => r.perspective === 'RECEIVE');
  if (!main) {
    return (
      <Screen title="테스트 결과" onBack={nav.back}>
        <Body>아직 결과가 없어요.</Body>
        <Button
          label="테스트 시작하기"
          onPress={() => nav.replace({ name: 'loveTest', perspective: 'RECEIVE' })}
        />
      </Screen>
    );
  }
  const everyone = stats.love_language.ALL;
  const genders = stats.my_type_genders;
  const others = Object.entries(LOVE_TYPES).filter(([type]) => !main.primary_types.includes(type));
  return (
    <Screen title="테스트 결과" onBack={nav.back}>
      {main.character && (
        <CharacterCard
          code={main.character}
          heading="나의 연애 캐릭터"
          onOpen={open}
        />
      )}
      {stats.same_character_ratio != null && (
        <Hint>나와 같은 캐릭터 조합(남·여 합산)은 {stats.same_character_ratio}%예요.</Hint>
      )}
      <LinkRow label="연애 캐릭터 도감" value="20종" onPress={() => setView({ kind: 'book' })} />
      {main.primary_types.map(type => {
        const info = LOVE_TYPES[type];
        return (
          info && (
            <Card key={type}>
              <Title>{info.label}</Title>
              <Body>{info.character}</Body>
              <Hint>{info.tags.join(' ')}</Hint>
              <Body>{info.summary}</Body>
              <Body>연애 스타일: {info.style}</Body>
              <Body>좋은 점: {info.strength}</Body>
              <Body>살펴볼 점: {info.caution}</Body>
              <Body>이렇게 해 주면 좋아요: {info.tip}</Body>
            </Card>
          )
        );
      })}
      {LOVE_TYPES[main.primary_types[0]] && <Fit type={main.primary_types[0]} />}
      {main.primary_types.length > 1 && <Hint>점수가 같아서 대표 유형이 두 개예요.</Hint>}
      {results.map(r => (
        <Scores key={r.perspective} result={r} />
      ))}
      <Card>
        <Title>다른 사람들은</Title>
        {everyone ? (
          <>
            {stats.same_type_ratio != null && <Body>나와 같은 유형은 {stats.same_type_ratio}%예요.</Body>}
            {Object.entries(everyone).map(([type, percent]) => (
              <Bar
                key={type}
                label={LOVE_TYPES[type]?.label ?? type}
                percent={percent}
                strong={type === stats.my_type}
              />
            ))}
            {genders && (
              <Hint>
                같은 유형의 성별:{' '}
                {GENDERS.map(([code, label]) => `${label} ${genders[code] ?? 0}%`).join(' · ')}
              </Hint>
            )}
          </>
        ) : (
          <Body>{stats.min_sample}명 이상 참여하면 분포를 보여 드려요.</Body>
        )}
      </Card>
      <Card>
        <Title>다른 유형도 알아두기</Title>
        {others.map(([type, info]) => (
          <Body key={type}>
            {info.label}: {info.tip}
          </Body>
        ))}
      </Card>
      <Hint>{DISCLAIMER}</Hint>
    </Screen>
  );
}
