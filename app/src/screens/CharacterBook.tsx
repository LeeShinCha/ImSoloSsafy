// 연애 캐릭터 도감: 20종 목록과 상세. 서버 호출 없이 앱에 든 설명만 보여 준다.
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { CHARACTER_CODES, CHARACTERS, characterTags } from '../content/characters';
import { DISCLAIMER } from '../content/loveTypes';
import { useNav } from '../nav';
import { CharacterArt, CharacterCard } from '../ui/CharacterCard';
import { Choice, Hint, Screen } from '../ui/kit';
import { color } from '../ui/theme';

type Filter = 'ALL' | 'MALE' | 'FEMALE';
const FILTERS: [Filter, string][] = [
  ['ALL', '전체'],
  ['MALE', '남자 캐릭터'],
  ['FEMALE', '여자 캐릭터'],
];

export function CharacterBook() {
  const nav = useNav();
  const [filter, setFilter] = useState<Filter>('ALL');
  const codes = CHARACTER_CODES.filter(code => filter === 'ALL' || CHARACTERS[code].gender === filter);
  return (
    <Screen title="연애 캐릭터 도감" onBack={nav.back}>
      <Hint>받고 싶은 사랑의 언어 상위 두 가지와 성별로 캐릭터가 정해져요.</Hint>
      <Choice options={FILTERS} value={filter} onChange={v => setFilter(v ?? 'ALL')} />
      <View style={styles.grid}>
        {codes.map(code => (
          <Pressable
            key={code}
            accessibilityRole="button"
            accessibilityLabel={CHARACTERS[code].name}
            onPress={() => nav.push({ name: 'character', code })}
            style={styles.cell}
          >
            <CharacterArt code={code} size={140} />
            <Text style={styles.tags}>{characterTags(code)}</Text>
            <Text style={styles.name}>{CHARACTERS[code].name}</Text>
          </Pressable>
        ))}
      </View>
      <Hint>{DISCLAIMER}</Hint>
    </Screen>
  );
}

export function CharacterDetail({ code }: { code: string }) {
  const nav = useNav();
  const c = CHARACTERS[code];
  return (
    <Screen title={c?.name ?? '연애 캐릭터'} onBack={nav.back}>
      <CharacterCard code={code} onOpen={next => nav.replace({ name: 'character', code: next })} />
      <Hint>{DISCLAIMER}</Hint>
    </Screen>
  );
}

const styles = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, justifyContent: 'space-between' },
  cell: { width: 140, gap: 4, paddingBottom: 8 },
  tags: { color: color.sub, fontSize: 12 },
  name: { color: color.ink, fontSize: 15, fontWeight: '600' },
});
