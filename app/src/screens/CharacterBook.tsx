// 연애 캐릭터 도감: 20종 목록과 상세. 서버 호출 없이 앱에 든 설명만 보여 준다.
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { CHARACTER_CODES, CHARACTERS, characterTags } from '../content/characters';
import { DISCLAIMER } from '../content/loveTypes';
import { CharacterArt, CharacterCard } from '../ui/CharacterCard';
import { Choice, Hint, Screen } from '../ui/kit';
import { color } from '../ui/theme';

type Filter = 'ALL' | 'MALE' | 'FEMALE';
const FILTERS: [Filter, string][] = [
  ['ALL', '전체'],
  ['MALE', '남자 캐릭터'],
  ['FEMALE', '여자 캐릭터'],
];

/** 공용 화면 목록(App.tsx)을 건드리지 않도록 결과 화면 안에서 연다. */
export function CharacterBook({ onBack, onOpen }: { onBack: () => void; onOpen: (code: string) => void }) {
  const [filter, setFilter] = useState<Filter>('ALL');
  const codes = CHARACTER_CODES.filter(code => filter === 'ALL' || CHARACTERS[code].gender === filter);
  return (
    <Screen title="연애 캐릭터 도감" onBack={onBack}>
      <Hint>받고 싶은 사랑의 언어 상위 두 가지와 성별로 캐릭터가 정해져요.</Hint>
      <Choice options={FILTERS} value={filter} onChange={v => setFilter(v ?? 'ALL')} />
      <View style={styles.grid}>
        {codes.map(code => (
          <Pressable
            key={code}
            accessibilityRole="button"
            accessibilityLabel={CHARACTERS[code].name}
            onPress={() => onOpen(code)}
            style={styles.cell}
          >
            <CharacterArt code={code} size={140} />
            <Text style={styles.name}>{CHARACTERS[code].name}</Text>
            <Text style={styles.tags}>{characterTags(code)}</Text>
          </Pressable>
        ))}
      </View>
      <Hint>{DISCLAIMER}</Hint>
    </Screen>
  );
}

export function CharacterDetail({
  code,
  onBack,
  onOpen,
}: {
  code: string;
  onBack: () => void;
  onOpen: (code: string) => void;
}) {
  const c = CHARACTERS[code];
  return (
    <Screen title={c?.name ?? '연애 캐릭터'} onBack={onBack}>
      <CharacterCard code={code} onOpen={onOpen} />
      <Hint>{DISCLAIMER}</Hint>
    </Screen>
  );
}

const styles = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, justifyContent: 'space-between' },
  cell: { width: 148, alignItems: 'center', gap: 2, paddingBottom: 12 },
  tags: { color: color.sub, fontSize: 13 },
  name: { marginTop: 8, color: color.ink, fontSize: 16, fontWeight: '700', textAlign: 'center' },
});
