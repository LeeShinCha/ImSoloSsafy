// 연애숙려캠프 판정단 네 명. 얼굴은 효원이 준 그림(assets/judge-*.webp)이다.
// 부르는 이름은 서버가 준 것(display_name)을 쓰고, 여기의 role은 그 옆에 붙는 역할이다.
import { esc } from './ui.js';

export const JUDGES = {
  REALITY: { role: '현실 판단가', face: 'reality' },
  MIND: { role: '마음 분석가', face: 'mind' },
  RESPONSIBILITY: { role: '책임 분석가', face: 'responsibility' },
  COACH: { role: '행동 코치', face: 'coach' },
};
export const SPEAKERS = ['REALITY', 'MIND', 'RESPONSIBILITY']; // 판정 이유를 말하는 셋. 행동 코치는 따로 나타난다

// 이름이 늘 바로 옆에 있어서 그림은 따로 읽어 주지 않는다
export const judgeFace = code => `<img class="judge-face" src="assets/judge-${JUDGES[code].face}.webp" alt="">`;

/** 얼굴과 이름, 그 아래로 이어지는 말풍선들. bubbles의 항목 하나가 말풍선 하나다. */
export const judgeSays = (code, name, bubbles) => `<div class="judge${code === 'COACH' ? ' coach' : ''}">
  ${judgeFace(code)}<div class="judge-says"><p class="judge-who"><strong>${esc(name)}</strong><small>${JUDGES[code].role}</small></p>
  ${bubbles.filter(Boolean).map(body => `<div class="judge-bubble">${body}</div>`).join('')}</div></div>`;
