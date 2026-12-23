// 그림은 벚꽃 궁궐 하나를 쓴다.
export const themeArt = key => `assets/blossom-${key}.webp`;

export const themeImage = (key, rest = '') => `<img src="${themeArt(key)}" alt="" ${rest}>`;

/** 흩날리는 꽃잎. 광장 메인 배너(home.js)에만 쓴다. */
export function themeAmbient() {
  return `<div class="theme-ambient" aria-hidden="true">${Array.from({ length: 34 }, (_, index) => {
    const x = (index * 29 + 6) % 100;
    const delay = -((index * 13) % 119) / 10;
    const duration = 7 + index % 6;
    return `<i style="--x:${x}%;--delay:${delay}s;--duration:${duration}s;--petal:${8 + (index * 7) % 11}px"></i>`;
  }).join('')}</div>`;
}
