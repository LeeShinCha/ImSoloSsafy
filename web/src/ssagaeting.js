import { esc } from './ui.js';

function serviceCard({ path, title, description, detail, select, kind }) {
  return `<a class="ssagaeting-card ssagaeting-card--${kind}" href="#ssagaeting/${path}">
    <div>
      <h2>${esc(title)}</h2>
      <p>${esc(description)}</p>
      <p class="ssagaeting-card-detail">${esc(detail)}</p>
    </div>
    <span class="ssagaeting-cta">${esc(select)} <span aria-hidden="true">↗</span></span>
  </a>`;
}

export function ssagaetingPage(app) {
  app.innerHTML = `<section class="ssagaeting-home" aria-label="싸개팅">
    <a class="ssagaeting-hero" href="#ssagaeting/blind" aria-labelledby="ssagaeting-blind-title" aria-describedby="ssagaeting-blind-description">
      <img src="assets/ssagaeting-blind-hero.webp" class="ssagaeting-hero-art"
        width="1800" height="600" alt="카페에서 남녀 다섯 명씩 마주 앉아 대화하는 모습" decoding="async">
      <div class="ssagaeting-hero-copy">
        <h1 id="ssagaeting-blind-title">5대5 블라인드 소개팅</h1>
        <p id="ssagaeting-blind-description">대화를 하면서 새로운 이성을 만나보세요</p>
        <span class="ssagaeting-cta">참여하기 <span aria-hidden="true">↗</span></span>
      </div>
    </a>
    <div class="ssagaeting-services">
      ${serviceCard({
        path: 'intro',
        title: '친구 소개하기',
        description: '다른 사람이 올린 친구 소개를 둘러보세요.',
        detail: '연인이 필요한 내 친구도 소개할 수 있어요.',
        select: '소개글 보기',
        kind: 'intro',
      })}
      ${serviceCard({
        path: 'friends',
        title: '친구 찾기',
        description: '새로운 친구를 찾아보세요.',
        detail: '관심사가 같은 친구나, 영화·동아리 활동을 같이 할 사람을 찾아볼 수 있어요.',
        select: '둘러보기',
        kind: 'friends',
      })}
    </div>
  </section>`;
}
