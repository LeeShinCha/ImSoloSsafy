import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { CHARACTER_ART, CHARACTERS, characterTags } from '../content/characters';
import { Body, Card, Hint, Row, Title } from './kit';
import { color } from './theme';

/** 캐릭터 그림. size를 주면 정사각형 썸네일로 자른다. */
export function CharacterArt({ code, size }: { code: string; size?: number }) {
  const art = CHARACTER_ART[code];
  if (!art) {
    return null;
  }
  return (
    <Image
      source={art}
      accessibilityLabel={`${CHARACTERS[code]?.name ?? ''} 그림`}
      style={size ? [styles.thumb, { width: size, height: size }] : styles.art}
      resizeMode="cover"
    />
  );
}

/** 결과 화면·도감 상세에 쓰는 캐릭터 설명. onOpen을 주면 잘 맞는·맞춰 갈 캐릭터를 누를 수 있다. */
export function CharacterCard({
  code,
  heading,
  onOpen,
}: {
  code: string;
  heading?: string;
  onOpen?: (code: string) => void;
}) {
  const c = CHARACTERS[code];
  if (!c) {
    return null;
  }
  return (
    <Card>
      {heading && <Hint>{heading}</Hint>}
      <CharacterArt code={code} />
      <Hint>{characterTags(code)}</Hint>
      <Title>{c.name}</Title>
      <Body>{c.personality}</Body>
      <Title>연애할 때</Title>
      <Body>{c.traits}</Body>
      <Pair title="잘 맞는 캐릭터" codes={c.good} reason={c.goodReason} onOpen={onOpen} />
      <Pair title="맞춰 가면 좋은 캐릭터" codes={c.adjust} reason={c.adjustReason} onOpen={onOpen} />
    </Card>
  );
}

function Pair({
  title,
  codes,
  reason,
  onOpen,
}: {
  title: string;
  codes: string[];
  reason: string;
  onOpen?: (code: string) => void;
}) {
  return (
    <View style={styles.pair}>
      <Title>{title}</Title>
      <Row wrap>
        {codes.map(code => (
          <CharacterChip key={code} code={code} onPress={onOpen && (() => onOpen(code))} />
        ))}
      </Row>
      <Body>{reason}</Body>
    </View>
  );
}

/** 작은 그림 + 이름. onPress가 없으면 누를 수 없다. */
export function CharacterChip({ code, onPress }: { code: string; onPress?: () => void }) {
  const name = CHARACTERS[code]?.name ?? code;
  return (
    <Pressable
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={name}
      disabled={!onPress}
      onPress={onPress}
      style={styles.chip}
    >
      <CharacterArt code={code} size={32} />
      <Text style={styles.chipText}>{name}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  art: { width: '100%', aspectRatio: 307 / 256, borderRadius: 12, backgroundColor: color.line },
  thumb: { borderRadius: 10, backgroundColor: color.line },
  pair: { gap: 6, paddingTop: 4 },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingVertical: 4,
    paddingRight: 12,
    paddingLeft: 4,
    borderRadius: 20,
    backgroundColor: color.primarySoft,
  },
  chipText: { color: color.ink, fontSize: 14 },
});
