import { Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { color, s } from '../../community/ui/kit';
import cheer from './stickers/puppy-cheer.gif';
import heart from './stickers/puppy-heart.gif';
import typing from './stickers/cat-type.gif';
import tears from './stickers/cat-cry.gif';
import dm from './stickers/cat-dm.gif';
import fire from './stickers/dog-fire.gif';
import pop from './stickers/cat-pop.gif';
import dj from './stickers/dog-dj.gif';
import enter from './stickers/dog-enter.gif';
import cool from './stickers/cat-cool.gif';
import dig from './stickers/dog-dig.gif';
import popcorn from './stickers/cat-popcorn.gif';

import shiba from './stickers/shiba.gif';
import persian from './stickers/persian.gif';
import corgi from './stickers/corgi.gif';
import siamese from './stickers/siamese.gif';
import husky from './stickers/husky.gif';
import tabby from './stickers/tabby.gif';
import poodle from './stickers/poodle.gif';
import british from './stickers/british.gif';

const stickers = [
  { label: '시바견 하트', image: shiba },
  { label: '페르시안 오열', image: persian },
  { label: '코기 눈치', image: corgi },
  { label: '샴 한 모금', image: siamese },
  { label: '허스키 하울링', image: husky },
  { label: '치즈냥 봉고', image: tabby },
  { label: '푸들 박수', image: poodle },
  { label: '브리티시 졸음', image: british },

  { label: '폰 보고 경악하는 고양이', image: dm },
  { label: '불타는 사무실에서 커피 한 잔', image: fire },
  { label: '팝캣', image: pop },
  { label: '둠칫둠칫 불독', image: dj },
  { label: '의기양양 엔터키', image: enter },
  { label: '선글라스 고양이', image: cool },
  { label: '땅굴로 도망가는 강아지', image: dig },
  { label: '팝콘각', image: popcorn },
];

// 이전에 등록한 댓글의 멍냥콘도 표시한다.
const commentStickers = [
  ...stickers,
  { label: '강아지 만세', image: cheer },
  { label: '강아지 하트', image: heart },
  { label: '고양이 키보드 연타', image: typing },
  { label: '고양이 폭풍 눈물', image: tears },
];

export type Sticker = (typeof stickers)[number];

// 댓글 마지막 줄에 고정된 이름만 저장한다. 이미지 파일은 게시판 번들에서 가져온다.
export function commentBody(text: string, sticker: Sticker | null) {
  const body = text.trim();
  if (!sticker) return body;
  return [body, `[멍냥콘 ${sticker.label}]`].filter(Boolean).join('\n');
}

export function StickerImage({ sticker, small = false }: { sticker: Sticker; small?: boolean }) {
  const source = typeof sticker.image === 'string' ? { uri: sticker.image } : sticker.image;
  return <Image accessibilityLabel={sticker.label} source={source} style={small ? styles.small : styles.image} />;
}

export function BoardStickerPicker({ selected, onChange }: {
  selected: Sticker | null;
  onChange: (sticker: Sticker) => void;
}) {
  return (
    <ScrollView style={{ maxHeight: 176 }} contentContainerStyle={s.wrap} nestedScrollEnabled keyboardShouldPersistTaps="handled">
      {stickers.map(sticker => (
        <Pressable key={sticker.label} accessibilityRole="button" accessibilityLabel={`${sticker.label} 넣기`}
          accessibilityState={{ selected: selected === sticker }}
          style={[styles.option, selected === sticker && styles.selected]}
          onPress={() => onChange(sticker)}>
          <StickerImage sticker={sticker} small />
        </Pressable>
      ))}
    </ScrollView>
  );
}

export function BoardText({ text }: { text: string | null }) {
  if (!text) return null;
  const start = text.lastIndexOf('\n') + 1;
  const lastLine = text.slice(start);
  const sticker = commentStickers.find(item => commentBody('', item) === lastLine);
  if (!sticker) return <Text style={s.body}>{text}</Text>;
  return (
    <View style={styles.content}>
      {start > 0 && <Text style={s.body}>{text.slice(0, start - 1)}</Text>}
      <StickerImage sticker={sticker} />
    </View>
  );
}

const styles = StyleSheet.create({
  content: { gap: 6 },
  option: { borderWidth: 2, borderColor: color.bg, borderRadius: 9, overflow: 'hidden' },
  selected: { borderColor: color.primary },
  image: { width: 148, height: 148, borderRadius: 6 },
  small: { width: 72, height: 72, borderRadius: 6 },
});
