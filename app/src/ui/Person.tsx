import { useState } from 'react';
import { Image, Pressable, StyleSheet, View } from 'react-native';

import { photoSource, type Schemas } from '../api/client';
import { characterTags } from '../content/characters';
import { LOVE_TYPES } from '../content/loveTypes';
import { CharacterChip } from './CharacterCard';
import { CAMPUSES, DATE_STYLES, labelOf, RELIGIONS } from '../labels';
import { Body, Card, Hint, Title } from './kit';
import { color } from './theme';

/** 추천 카드와 매칭 상세가 함께 쓰는 사람 정보. 본인이 공개한 것만 온다. */
export function Person({ person }: { person: Schemas['PersonOut'] }) {
  const love = person.love_language_type ? LOVE_TYPES[person.love_language_type] : undefined;
  const facts = [
    ...person.traits.map(t => `${t.label} ${t.value}`),
    person.mbti,
    person.height_cm && `${person.height_cm}cm`,
    person.religion && `종교 ${labelOf(RELIGIONS, person.religion)}`,
  ].filter(Boolean);
  return (
    <Card>
      <PhotoPager name={person.name} photos={person.photos} />
      <Title>
        {person.name}, {person.age}
      </Title>
      {person.campus && <Hint>{labelOf(CAMPUSES, person.campus)} 캠퍼스</Hint>}
      {person.bio && <Body>{person.bio}</Body>}
      {facts.length > 0 && <Body>{facts.join(' · ')}</Body>}
      {love && <Body>사랑의 언어: {love.label}</Body>}
      {person.love_character && (
        <View style={styles.character}>
          <CharacterChip code={person.love_character} />
          <Hint>{characterTags(person.love_character)}</Hint>
        </View>
      )}
      {person.interests.length > 0 && <Body>취미: {person.interests.join(', ')}</Body>}
      {person.date_styles.length > 0 && (
        <Body>좋아하는 데이트: {person.date_styles.map(s => labelOf(DATE_STYLES, s)).join(', ')}</Body>
      )}
      {person.hashtags.length > 0 && <Hint>{person.hashtags.map(t => `#${t}`).join(' ')}</Hint>}
      {person.sns_handle && <Body>SNS: {person.sns_handle}</Body>}
    </Card>
  );
}

function PhotoPager({ name, photos }: { name: string; photos: Schemas['PersonOut']['photos'] }) {
  const [index, setIndex] = useState(0);
  const photo = photos[index];
  if (!photo) {
    return null;
  }
  return (
    <Pressable
      accessibilityRole="imagebutton"
      accessibilityLabel={`${name} 사진 ${index + 1}/${photos.length}`}
      disabled={photos.length < 2}
      onPress={() => setIndex((index + 1) % photos.length)}
    >
      <Image source={photoSource(photo.url)} style={styles.photo} />
      {photos.length > 1 && (
        <View style={styles.dots}>
          {photos.map((p, i) => (
            <View key={p.url} style={[styles.dot, i === index && styles.dotOn]} />
          ))}
        </View>
      )}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  character: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  photo: { width: '100%', aspectRatio: 1, borderRadius: 12, backgroundColor: color.line },
  dots: { flexDirection: 'row', justifyContent: 'center', gap: 6, paddingTop: 8 },
  dot: { width: 7, height: 7, borderRadius: 4, backgroundColor: color.line },
  dotOn: { backgroundColor: color.primary },
});
