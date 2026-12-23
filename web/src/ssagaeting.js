// 싸개팅 첫 화면: 5대5 블라인드 자리, 친구가 소개한 사람들의 한마디, 친구 찾기
import { label, RELATIONSHIPS } from '../../app/src/screens/friends/labels.ts';
import { api } from './api.js';
import { $, esc, icon } from './ui.js';

// 얼굴을 가린 다섯 명과 다섯 명. 머리 모양만 다르다. 마지막 자리는 비어 있다
const HAIR = [
  'M20 27a12 12 0 0 1 24 0v17c0 3-24 3-24 0z',
  'M26.5 12a5.5 5.5 0 1 1 11 0c0 2.4-1.6 3.4-2.6 5.2h-5.8c-1-1.800-2.600-2.800-2.600-5.200z',
  'M18 29a14 14 0 0 1 28 0v7H18z',
  'M41 19c9 0 12 9 8 21-3-3-7-6-8-10z',
  'M19 20a5 5 0 0 1 6-6 7 7 0 0 1 14 0 5 5 0 0 1 6 6c4 4 2 11-3 12H22c-5-1-7-8-3-12z',
  'M21 25a11 11 0 0 1 22 0z',
  'M20 23a12 12 0 0 1 24 0h8v3.4H20z',
  'M20.500 28c-1.500-9 3.500-15 12-15 9 0 13 5 11.500 14.500l-3.500-6c-6 1.500-11 1-14-1-2.500 1.500-5 3.500-6 7.500z',
  'M17 24a15 13 0 0 1 30 0c0 5-4 8-8 8H25c-4 0-8-3-8-8z',
];
const seat = hair => `<svg viewBox="0 0 64 64"><path d="M12 64c0-14 8-21 20-21s20 7 20 21zM22 27a10 10.6 0 1 0 20 0 10 10.6 0 1 0-20 0z"/><path d="${hair}"/></svg>`;
const seats = `<div class="blind-seats" aria-hidden="true">${HAIR.map(hair => `<span>${seat(hair)}</span>`).join('')}<span class="open">내 자리</span></div>`;

async function showIntros(list) {
  const intros = await api.get('/intros').catch(() => []); // 못 받아도 아래 줄로 들어갈 수 있다
  const lines = intros.filter(intro => intro.published?.reason).slice(0, 3);
  if (!lines.length || !list.isConnected) return;
  list.innerHTML = lines.map(({ published, relationship }) => `<li><a href="#ssagaeting/intro">
    <q>${esc(published.reason)}</q>
    <small>작성자와 ${esc(label(RELATIONSHIPS, relationship))}${published.hashtags?.length ? ` · ${published.hashtags.map(tag => `#${esc(tag)}`).join(' ')}` : ''}</small>
  </a></li>`).join('');
}

const row = (path, title, text) =>
  `<a class="row" href="#ssagaeting/${path}"><span><strong>${title}</strong><small>${text}</small></span>${icon('next')}</a>`;

export function ssagaetingPage(app) {
  app.innerHTML = `<section class="mingle" aria-label="싸개팅">
    <a class="blind-invite" href="#ssagaeting/blind" aria-describedby="blindAbout">
      ${seats}
      <h1>5대5 블라인드 소개팅</h1>
      <p id="blindAbout">열 명이 모이면 대화방이 열려요. 사진과 실명은 가리고, 별명으로 먼저 이야기해요.</p>
      <span class="btn primary">참여하기</span>
    </a>
    <div>
      <h2>친구가 소개해요</h2>
      <ul class="intro-lines" data-intros></ul>
      <div class="menu">
        ${row('intro', '친구 소개하기', '소개글을 보고, 연인이 필요한 내 친구도 소개해요')}
        ${row('friends', '친구 찾기', '영화나 동아리 활동을 같이 할 사람을 찾아요')}
      </div>
    </div>
  </section>`;
  void showIntros($('[data-intros]', app));
}
