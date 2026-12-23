import { readSticker, stickers, withSticker } from '../../src/screens/board/stickers';

test.each(stickers)('수정할 때 멍냥콘 $name 과 본문을 분리한다', sticker => {
  for (const text of ['', '첫 줄\n둘째 줄']) {
    expect(readSticker(withSticker(text, sticker))).toEqual({ text, sticker });
  }
});

test('알 수 없는 멍냥콘과 본문 중간에 적은 표시는 원문을 유지한다', () => {
  for (const text of ['[멍냥콘:없는 이름]', '[멍냥콘:하트]\n다음 줄', '예시 [멍냥콘:하트]']) {
    expect(readSticker(text)).toEqual({ text, sticker: undefined });
  }
});
