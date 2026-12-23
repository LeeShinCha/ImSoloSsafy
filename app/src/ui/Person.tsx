import { useState } from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';

import { photoSource, type Schemas } from '../api/client';
import { characterTags } from '../content/characters';
import { LOVE_TYPES } from '../content/loveTypes';
import { CharacterChip } from './CharacterCard';
import { CAMPUSES, DATE_STYLES, labelOf, RELIGIONS } from '../labels';
import { Body, Hint } from './kit';
import { color } from './theme';

/** 추천 카드와 매칭 상세가 함께 쓰는 사람 정보. 본인이 공개한 것만 온다. 사진이 먼저, 그다음 이름과 한 줄 소개다. */
export function Person({ person }: { person: Schemas['PersonOut'] }) {
  const love = person.love_language_type ? LOVE_TYPES[person.love_language_type] : undefined;
  const facts = [
    ...person.traits.map(t => `${t.label} ${t.value}`),
    person.mbti,
    person.height_cm && `${person.height_cm}cm`,
    person.religion && `종교 ${labelOf(RELIGIONS, person.religion)}`,
  ].filter(Boolean);
  return (
    <View style={styles.person}>
      <PhotoPager name={person.name} photos={person.photos} />
      <View>
        <Text accessibilityRole="header" style={styles.name}>
          {person.name}, {person.age}
        </Text>
        {person.campus && <Hint>{labelOf(CAMPUSES, person.campus)} 캠퍼스</Hint>}
      </View>
      {person.bio && <Text style={styles.bio}>{person.bio}</Text>}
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
    </View>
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
  person: { gap: 10 },
  photo: { width: '100%', aspectRatio: 0.92, borderRadius: 28, backgroundColor: color.wash },
  name: { fontSize: 28, lineHeight: 36, fontWeight: '800', letterSpacing: -1, color: color.ink },
  bio: { fontSize: 18, lineHeight: 27, color: color.ink },
  dots: { position: 'absolute', top: 12, left: 16, right: 16, flexDirection: 'row', gap: 5 },
  dot: { flex: 1, height: 4, borderRadius: 2, backgroundColor: '#FFFFFF', opacity: 0.55 },
  dotOn: { opacity: 1 },
});
