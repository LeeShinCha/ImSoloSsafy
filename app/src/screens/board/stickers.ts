import type { ImageSourcePropType } from 'react-native';

export type Sticker = { name: string; source: ImageSourcePropType };

export const stickers: Sticker[] = [
  { name: '하트', source: require('./meongnyang/shiba.gif') },
  { name: '오열', source: require('./meongnyang/persian.gif') },
  { name: '눈치', source: require('./meongnyang/corgi.gif') },
  { name: '한 모금', source: require('./meongnyang/siamese.gif') },
  { name: '하울링', source: require('./meongnyang/husky.gif') },
  { name: '봉고', source: require('./meongnyang/tabby.gif') },
  { name: '박수', source: require('./meongnyang/poodle.gif') },
  { name: '졸음', source: require('./meongnyang/british.gif') },
  { name: '경악', source: require('./meongnyang/cat-dm.gif') },
  { name: '현실 도피', source: require('./meongnyang/dog-fire.gif') },
  { name: '팝캣', source: require('./meongnyang/cat-pop.gif') },
  { name: '둠칫둠칫', source: require('./meongnyang/dog-dj.gif') },
  { name: '엔터키', source: require('./meongnyang/dog-enter.gif') },
  { name: '선글라스', source: require('./meongnyang/cat-cool.gif') },
  { name: '잠수', source: require('./meongnyang/dog-dig.gif') },
  { name: '팝콘각', source: require('./meongnyang/cat-popcorn.gif') },
];

// 마지막 줄에만 멍냥콘을 저장한다. 이전 버전에서도 이름이 보이고 기존 본문 검증을 그대로 거친다.
export function withSticker(text: string, sticker?: Sticker) {
  if (!sticker) return text;
  const tag = `[멍냥콘:${sticker.name}]`;
  return text.trim() ? `${text.trimEnd()}\n${tag}` : tag;
}

export function readSticker(body: string) {
  const lastLine = body.lastIndexOf('\n') + 1;
  const tag = body.slice(lastLine);
  const sticker = stickers.find(item => withSticker('', item) === tag);
  return { text: sticker ? body.slice(0, lastLine).trimEnd() : body, sticker };
}
