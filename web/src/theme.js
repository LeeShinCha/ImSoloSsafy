// 그림은 벚꽃 궁궐 하나를 쓴다.
export const themeArt = key => `assets/blossom-${key}.webp`;

export const themeImage = (key, rest = '') => `<img src="${themeArt(key)}" alt="" ${rest}>`;
