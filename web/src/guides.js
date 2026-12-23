import { themeImage } from './theme.js';

// 탭: [안내원, 그림, 안내 문구]
const GUIDES = {
  home: ['광장 안내원', 'home', '광장에 온 걸 환영해요! 다양한 테스트를 해 보고, 연애 유형 도감도 둘러보세요.'],
  camp: ['캠프 안내원', 'test', '사연을 적으면 AI 판정단이 살펴봐요. 다른 사람이 공개한 사연에는 투표할 수 있어요.'],
  feed: ['지도 안내원', 'feed', '나와 잘 맞는 사람을 보고, 친구도 찾을 수 있어요. 관심은 서로 보냈을 때만 매칭으로 이어져요.'],
  matches: ['인연 안내원', 'matches', '서로 관심을 보낸 인연이 여기에 모여요. 매칭된 사람이나 내가 보낸 관심을 확인할 수 있어요.'],
  board: ['게시판 안내원', 'home', '자유, 연애, 고민상담, 밸런스게임 게시판에서 익명으로 이야기해요.'],
  me: ['프로필 기록관', 'me', '여기에서 내 프로필과 이상형을 바꾸고, 어떤 정보를 보여 줄지 직접 고를 수 있어요.'],
};

// 커플에게는 추천·이상형이 없으므로 안내도 다르게 한다
const COUPLE_TEXT = {
  feed: '관심사가 비슷한 친구를 찾고, 친구 소개도 볼 수 있어요.',
  me: '여기에서 내 프로필을 바꾸고, 어떤 정보를 보여 줄지 직접 고를 수 있어요.',
};
let forCouple = false;

const seen = new Set();
const toggle = document.querySelector('#tabGuide');
let active;

function dismiss() {
  document.querySelector('.tab-guide')?.remove();
  toggle.setAttribute('aria-expanded', 'false');
}

function show() {
  const [name, picture, text] = GUIDES[active];
  const message = (forCouple && COUPLE_TEXT[active]) || text;
  const guide = document.createElement('aside');
  guide.id = 'guidePanel';
  guide.className = 'tab-guide';
  guide.setAttribute('aria-label', name);
  guide.innerHTML = `${themeImage(`guide-${picture}`, 'class="tab-guide-portrait"')}
    <div class="tab-guide-copy" role="status"><strong>${name}</strong><p>${message}</p></div>
    <button type="button" class="tab-guide-close" aria-label="탭 안내 닫기">×</button>`;
  guide.querySelector('.tab-guide-close').onclick = () => {
    const hadFocus = guide.contains(document.activeElement);
    dismiss();
    if (hadFocus) toggle.focus();
  };
  document.body.append(guide);
  toggle.setAttribute('aria-expanded', 'true');
}

toggle.onclick = () => {
  if (!active) return;
  if (document.querySelector('.tab-guide')) dismiss();
  else show();
};

export function setTabGuide(tab, couple = false) {
  forCouple = couple;
  dismiss(); // 같은 탭 안에서 옮겨도 닫아서 테스트 버튼을 가리지 않게 한다
  if (tab === active) return;
  active = Object.prototype.hasOwnProperty.call(GUIDES, tab) ? tab : undefined;
  toggle.hidden = !active;
  if (active && !seen.has(active)) {
    seen.add(active);
    show();
  }
}
