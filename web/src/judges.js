// 연애숙려캠프 판정단: 우리가 만든 동물 캐릭터 네 명. 실존 인물의 이름·얼굴·말투는 쓰지 않는다 (기능명세서 F3-04 확정).
// 부르는 이름은 서버가 준 것(display_name)을 쓰고, 여기의 role은 그 옆에 붙는 역할이다. 그림은 여기서 그린 SVG다.
import { esc } from './ui.js';

const hanbok = (main, trim) => `<g><path d="M34 240c2-44 30-66 86-66s84 22 86 66z" fill="${main}"/>
  <path d="M88 178l34 62h16l-30-66z" fill="${trim}"/><path d="M152 178l-34 62h-14l28-66z" fill="#fffaf2"/><path d="M152 178l-34 62h-5l31-64z" fill="${trim}"/></g>`;
const gat = `<g><path d="M88 52c0-34 10-42 32-42s32 8 32 42z" fill="#27222e"/><ellipse cx="120" cy="54" rx="82" ry="13" fill="#27222e" opacity=".93"/><path d="M88 46c18 6 46 6 64 0v6c-18 6-46 6-64 0z" fill="#8d2f45"/></g>`;

const FACES = {
  // 곰: 눈썹이 일자이고 웃지 않는다
  REALITY: `${hanbok('#3f5573', '#22334a')}
    <circle cx="66" cy="66" r="21" fill="#6d4a35"/><circle cx="174" cy="66" r="21" fill="#6d4a35"/><circle cx="66" cy="66" r="11" fill="#c08f6d"/><circle cx="174" cy="66" r="11" fill="#c08f6d"/>
    <path d="M120 42c46 0 70 30 70 70s-28 70-70 70-70-30-70-70 24-70 70-70z" fill="#7d5640"/>
    <ellipse cx="120" cy="139" rx="35" ry="28" fill="#e2bd9b"/><path d="M106 123h28c3 0 4 4 2 6l-12 11c-2 2-6 2-8 0l-12-11c-2-2-1-6 2-6z" fill="#2d2024"/>
    <path d="M120 140v9M105 153h30" stroke="#2d2024" stroke-width="4" stroke-linecap="round" fill="none"/>
    <path d="M78 88h27M135 88h27" stroke="#2d2024" stroke-width="7" stroke-linecap="round"/>
    <path d="M81 101h22c0 9-5 13-11 13s-11-4-11-13zM137 101h22c0 9-5 13-11 13s-11-4-11-13z" fill="#fffaf2"/><circle cx="94" cy="105" r="5" fill="#2d2024"/><circle cx="146" cy="105" r="5" fill="#2d2024"/>${gat}`,
  // 수달: 눈웃음, 두 손으로 찻잔
  MIND: `${hanbok('#e7a9b4', '#a6536c')}
    <circle cx="62" cy="78" r="13" fill="#6b4d3c"/><circle cx="178" cy="78" r="13" fill="#6b4d3c"/>
    <path d="M120 44c44 0 72 28 72 66 0 42-32 70-72 70s-72-28-72-70c0-38 28-66 72-66z" fill="#8b6750"/>
    <path d="M120 104c36 0 60 14 60 34s-26 42-60 42-60-22-60-42 24-34 60-34z" fill="#f6e2c8"/>
    <path d="M76 104c5-9 17-9 22 0M142 104c5-9 17-9 22 0" stroke="#2d2024" stroke-width="6" stroke-linecap="round" fill="none"/>
    <path d="M78 84c6-5 13-6 19-3M143 81c6-3 13-2 19 3" stroke="#5a3f31" stroke-width="5" stroke-linecap="round" fill="none"/>
    <ellipse cx="74" cy="128" rx="11" ry="7" fill="#eb9c9c" opacity=".8"/><ellipse cx="166" cy="128" rx="11" ry="7" fill="#eb9c9c" opacity=".8"/>
    <ellipse cx="120" cy="120" rx="12" ry="8" fill="#2d2024"/><path d="M120 128v6c-3 9-16 9-19 1M120 134c3 9 16 9 19 1" stroke="#2d2024" stroke-width="4" stroke-linecap="round" fill="none"/>
    <path d="M62 138l-26-4M62 148l-24 5M178 138l26-4M178 148l24 5" stroke="#5a3f31" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M92 198h56v14c0 14-12 22-28 22s-28-8-28-22z" fill="#fffaf2" stroke="#a6536c" stroke-width="3"/><path d="M120 224c-14-9-12-18-6-18 4 0 6 4 6 4s2-4 6-4c6 0 8 9-6 18z" fill="#cc5c78"/>
    <ellipse cx="90" cy="214" rx="13" ry="11" fill="#8b6750"/><ellipse cx="150" cy="214" rx="13" ry="11" fill="#8b6750"/>`,
  // 부엉이: 커다란 눈, 돋보기
  RESPONSIBILITY: `${hanbok('#5d7a68', '#33513f')}
    <path d="M58 40c18 2 34 10 42 22h40c8-12 24-20 42-22-4 16-4 26 0 42 8 58-16 100-62 100S50 140 58 82c4-16 4-26 0-42z" fill="#a98a68"/>
    <path d="M120 74c10-16 58-18 62 24 3 36-34 48-62 32-28 16-65 4-62-32 4-42 52-40 62-24z" fill="#f3e4c9"/>
    <circle cx="91" cy="101" r="25" fill="#fffdf6" stroke="#7a5f45" stroke-width="4"/><circle cx="149" cy="101" r="25" fill="#fffdf6" stroke="#7a5f45" stroke-width="4"/>
    <circle cx="94" cy="102" r="13" fill="#c9862b"/><circle cx="146" cy="102" r="13" fill="#c9862b"/><circle cx="94" cy="102" r="7" fill="#241a1e"/><circle cx="146" cy="102" r="7" fill="#241a1e"/><circle cx="97" cy="98" r="3" fill="#fff"/><circle cx="149" cy="98" r="3" fill="#fff"/>
    <path d="M66 73l40 11M174 73l-40 11" stroke="#6b5139" stroke-width="7" stroke-linecap="round"/>
    <path d="M120 114l11 12-11 17-11-17z" fill="#dd9a37"/><path d="M92 156c8 6 12 6 18 0 6 6 14 6 20 0 6 6 10 6 18 0" stroke="#7a5f45" stroke-width="4" stroke-linecap="round" fill="none"/>
    <path d="M186 214l22 20" stroke="#6b4a2a" stroke-width="11" stroke-linecap="round"/><circle cx="172" cy="200" r="21" fill="#d9f0f5cc" stroke="#6b4a2a" stroke-width="7"/><path d="M161 194c3-6 8-8 13-8" stroke="#fff" stroke-width="4" stroke-linecap="round" fill="none"/>`,
  // 호랑이: 송곳니와 머리띠
  COACH: `${hanbok('#8d2f45', '#5d1b2e')}
    <circle cx="64" cy="66" r="22" fill="#e58a35"/><circle cx="176" cy="66" r="22" fill="#e58a35"/><circle cx="64" cy="67" r="11" fill="#fff1dc"/><circle cx="176" cy="67" r="11" fill="#fff1dc"/>
    <path d="M120 42c46 0 74 28 74 68s-30 72-74 72-74-32-74-72 28-68 74-68z" fill="#f09a42"/>
    <path d="M120 120c14-10 52-8 58 14-8 28-32 48-58 48s-50-20-58-48c6-22 44-24 58-14z" fill="#fff4e4"/>
    <path d="M53 104l20 5M51 121l19 1M187 104l-20 5M189 121l-19 1M57 137l14-4M183 137l-14-4" stroke="#2b2026" stroke-width="7" stroke-linecap="round"/>
    <path d="M50 61c44 7 96 7 140 0l-1 19c-44 7-94 7-138 0z" fill="#3f6f8f"/><path d="M50 69c44 7 96 7 140 0" stroke="#ffd27a" stroke-width="4" fill="none"/>
    <path d="M76 88l28 11M164 88l-28 11" stroke="#2b2026" stroke-width="8" stroke-linecap="round"/>
    <path d="M80 104l24 4c-1 9-7 12-13 11s-11-7-11-15zM160 104l-24 4c1 9 7 12 13 11s11-7 11-15z" fill="#fffbe9"/><circle cx="94" cy="110" r="5" fill="#2b2026"/><circle cx="146" cy="110" r="5" fill="#2b2026"/>
    <path d="M108 128h24c3 0 4 3 2 5l-11 9c-2 2-4 2-6 0l-11-9c-2-2-1-5 2-5z" fill="#b8485a"/>
    <path d="M94 150c16 8 36 8 52 0-2 18-14 25-26 25s-24-7-26-25z" fill="#5e1c28"/><path d="M100 153l5 12 6-10zM140 153l-5 12-6-10z" fill="#fff"/>`,
};

export const JUDGES = {
  REALITY: { role: '현실 판단가', animal: '곰' },
  MIND: { role: '마음 분석가', animal: '수달' },
  RESPONSIBILITY: { role: '책임 분석가', animal: '부엉이' },
  COACH: { role: '행동 코치', animal: '호랑이' },
};
export const SPEAKERS = ['REALITY', 'MIND', 'RESPONSIBILITY']; // 판정 이유를 말하는 셋. 호랑이 코치는 따로 나타난다

export const judgeFace = code =>
  `<svg class="judge-face" viewBox="0 0 240 240" role="img" aria-label="${JUDGES[code].animal} 캐릭터">${FACES[code]}</svg>`;

/** 얼굴과 이름, 그 아래로 이어지는 말풍선들. bubbles의 항목 하나가 말풍선 하나다. */
export const judgeSays = (code, name, bubbles) => `<div class="judge${code === 'COACH' ? ' coach' : ''}">
  ${judgeFace(code)}<div class="judge-says"><p class="judge-who"><strong>${esc(name)}</strong><small>${JUDGES[code].role}</small></p>
  ${bubbles.filter(Boolean).map(body => `<div class="judge-bubble">${body}</div>`).join('')}</div></div>`;
