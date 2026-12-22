// 작품마다 하나씩 두는 대표 소품: 고양이 발도장, 계절별 식탁, 밀랍 봉인, 달력. (쪽지와 채팅창은 index.js 와 CSS 에서 그린다)
const svg = (box, body, name) => `<svg class="${name}" viewBox="${box}" aria-hidden="true">${body}</svg>`;

export const paw = () =>
  svg('0 0 60 60', '<ellipse cx="30" cy="40" rx="14" ry="11"/><ellipse cx="11" cy="27" rx="6" ry="8"/><ellipse cx="23" cy="15" rx="6" ry="9"/><ellipse cx="38" cy="15" rx="6" ry="9"/><ellipse cx="50" cy="27" rx="6" ry="8"/>', 'lt-paw');

export const seal = () =>
  svg('0 0 60 60', '<path d="M30 3c7 0 9 5 15 7s10 6 10 13-1 9 1 15-4 10-10 13-9 6-16 6-9-4-15-6S4 44 5 37s0-9-1-15S9 11 15 9s8-6 15-6Z"/><path class="lt-mark" d="M30 16v26M21 34c1 6 5 9 9 9s8-3 9-9M24 22h12"/><circle class="lt-mark" cx="30" cy="14" r="3"/>', 'lt-seal');

const ON_TABLE = {
  spring: ['이삿짐', '<path d="M46 10h28v22H46z"/><path class="lt-line" d="M60 10v22M46 17h28"/>'],
  summer: ['고지서', '<path d="M50 8h22v24H50z"/><path class="lt-line" d="M54 14h14M54 19h14M54 24h8"/>'],
  autumn: ['식은 저녁', '<path d="M42 20h36c0 8-6 12-18 12s-18-4-18-12Z"/><path class="lt-line" d="M38 20h44"/>'],
  winter: ['기념일 케이크', '<path d="M44 20h32v12H44z"/><path class="lt-line" d="M60 20v-9M44 26h32"/><circle cx="60" cy="8" r="2.5"/>'],
};
const SEASONS = { spring: '봄', summer: '여름', autumn: '가을', winter: '겨울' };

export const seasonTable = season => `<div class="lt-season" data-season="${season}">
  ${svg('0 0 120 60', `${ON_TABLE[season][1]}<path class="lt-wood" d="M10 32h100v6H10zM20 38h6v20h-6zM94 38h6v20h-6z"/>`, 'lt-table')}
  <span>${SEASONS[season]}의 식탁 · ${ON_TABLE[season][0]}</span></div>`;

/** 답한 만큼 칸이 채워지는 달력. 답의 내용은 드러내지 않는다. */
export const calendar = (count, filled) =>
  `<div class="lt-calendar" aria-hidden="true">${Array.from({ length: count }, (_, i) => `<i class="${i < filled - 1 ? 'on' : i === filled - 1 ? 'on new' : ''}">${i + 1}</i>`).join('')}</div>`;
