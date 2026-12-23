// 추천(관심 보내기·넘기기), 매칭 목록·상세(연락 수단·연결 해제·궁합), 보낸 관심, 신고·차단
import { api, ApiError } from './api.js';
import { characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER, LOVE_TYPES } from '../../app/src/content/loveTypes.ts';
import { CAMPUSES, DATE_STYLES, labelOf, RELIGIONS, REPORT_REASONS } from '../../app/src/labels.ts';
import { themeArt, themeImage } from './theme.js';
import { badge, showMatched, takeNew } from './news.js';
import { art, artKey, busy, characterChip, characterName, chips, chosen, closeModal, confirmBox, dateOf, esc, failed, head, loading, modal, toast } from './ui.js';

const EMPTY = {
  NOT_JOINED: ['매칭에 참여해 보세요', '테스트 결과와 이상형에 맞는 상대를 추천해요.', ['매칭 참여하기', '#join']],
  PAUSED: ['잠시 쉬는 중이에요', '다시 시작하면 추천을 받을 수 있어요.', ['설정 열기', '#me/ideal']],
  NOT_READY: ['확인할 것이 남아 있어요', '프로필을 완성해 주세요.', ['남은 항목 보기', '#join']],
  PREPARING: ['추천을 준비하고 있어요', '10분쯤 뒤에 다시 확인해 주세요.'],
  NO_CANDIDATES: [
    '조건에 맞는 사람이 아직 없어요',
    '이상형이나 나이 조건을 조정해 보세요.',
    ['조건 보기', '#me/ideal'],
  ],
  ALL_SEEN: ['오늘 추천을 모두 봤어요', '새로운 사람이 참여하면 여기에 보여 드릴게요.'],
};

const cover = p => p.photos?.[0]?.url ?? art(p.love_character ?? undefined);

const place = p => [p.campus && `${labelOf(CAMPUSES, p.campus)} 캠퍼스`, `${p.age}세`].filter(Boolean).join(' · ');

/** 추천 카드와 매칭 상세가 함께 쓰는 사람 정보 (본인이 공개한 것만 서버가 보낸다, F1-02). */
export function personHtml(p) {
  const facts = [
    ...p.traits.map(t => `${t.label} ${t.value}`),
    p.mbti,
    p.height_cm && `${p.height_cm}cm`,
    p.religion && `종교 ${labelOf(RELIGIONS, p.religion)}`,
  ].filter(Boolean);
  return `${p.photos.length ? `<div class="photo-row">${p.photos.map((ph, i) => `<img class="profile-art" src="${esc(ph.url)}" alt="${esc(p.name)} 사진 ${i + 1}">`).join('')}</div>` : ''}
    <h2>${esc(p.name)}</h2><small>${esc(place(p))}</small>
    ${p.bio ? `<p class="written">${esc(p.bio)}</p>` : ''}${facts.length ? `<p>${esc(facts.join(' · '))}</p>` : ''}
    ${p.love_character ? `<p>${characterChip(p.love_character)} <small>${esc(characterTags(p.love_character))}</small></p>` : ''}
    ${p.interests.length ? `<p>취미: ${esc(p.interests.join(', '))}</p>` : ''}
    ${p.date_styles.length ? `<p>좋아하는 활동: ${esc(p.date_styles.map(s => labelOf(DATE_STYLES, s)).join(', '))}</p>` : ''}
    ${p.hashtags.length ? `<p class="tags">${esc(p.hashtags.map(t => `#${t}`).join(' '))}</p>` : ''}
    ${p.sns_handle ? `<p>SNS: ${esc(p.sns_handle)}</p>` : ''}`;
}

/** 신고·차단. 상대에게 알리지 않는다. */
export function reportBlock(userId, onBlocked) {
  const open = () => {
    modal(`<h2>신고</h2><p>어떤 문제가 있었나요?</p>${chips('reason', REPORT_REASONS, [], true)}
      <label>자세한 내용 (선택)<textarea id="detail" maxlength="1000"></textarea></label><p class="error"></p>
      <div class="flex"><button type="button" id="send" class="primary">신고하기</button><button type="button" id="cancel">취소</button></div>`);
    document.querySelector('#cancel').onclick = closeModal;
    document.querySelector('#send').onclick = e =>
      busy(e.currentTarget, async () => {
        const [reason] = chosen('reason', document.querySelector('#dialog'));
        if (!reason) {
          throw new ApiError('VALIDATION_ERROR', '신고 이유를 골라 주세요.', 422);
        }
        const detail = document.querySelector('#detail').value.trim() || null;
        await api.post('/reports', { target_type: 'MATCH_PROFILE', target_id: userId, reason, detail });
        closeModal();
        toast('신고했어요. 운영자가 확인할게요.');
      });
  };
  const block = () =>
    confirmBox('서로 더 이상 보이지 않고, 매칭과 공유한 연락 수단도 없어져요. 상대에게 알리지 않아요.', '차단하기', async () => {
      await api.post('/blocks', { user_id: userId });
      toast('차단했어요.');
      onBlocked();
    });
  return { open, block };
}

/** 관심 보내기·넘기기 (추천 목록과 추천 맵이 같이 쓴다). 서로 관심이면 매칭 창을 띄운다. */
export async function reactTo(p, kind) {
  try {
    const r = await api.post('/reactions', { target_id: p.user_id, kind });
    if (r.matched && r.match_id != null) {
      showMatched(p.name, r.match_id);
    } else if (kind === 'LIKE') {
      toast('관심을 보냈어요. 상대에게는 알리지 않아요.');
    }
  } catch (e) {
    if (!(e instanceof ApiError && ['ALREADY_REACTED', 'USER_NOT_FOUND'].includes(e.code))) {
      throw e;
    }
  }
}

/** 추천인 자세히 보기. act(kind)를 주면 창 안에서 바로 관심·넘기기 (추천 맵). onGone: 반응·차단 뒤 화면에서 치우기 */
export function showPerson(p, onGone, act = null, likeLabel = '관심 보내기') {
  const rb = reportBlock(p.user_id, () => {
    closeModal();
    onGone();
  });
  modal(`${personHtml(p)}${p.value_match_rate != null ? `<p>가치관 일치율 ${p.value_match_rate}%</p>` : ''}
    ${act ? `<div class="flex"><button type="button" id="pass">넘기기</button><button type="button" id="like" class="like primary">♡ ${likeLabel}</button></div><p class="error"></p>` : ''}
    <p class="muted">${esc(DISCLAIMER)}</p><hr><div class="flex"><button type="button" id="rep">신고</button><button type="button" id="blk">차단</button></div>`);
  document.querySelector('#rep').onclick = rb.open;
  document.querySelector('#blk').onclick = rb.block;
  if (act) {
    for (const [id, kind] of [['#pass', 'PASS'], ['#like', 'LIKE']]) {
      const btn = document.querySelector(id);
      btn.onclick = () =>
        busy(btn, async () => {
          if (kind === 'PASS') closeModal();
          await act(kind);
          if (kind === 'LIKE' && document.querySelector('#later') == null) closeModal();
          onGone();
        });
    }
  }
}

export function coupleMatchingPage(app) {
  const destination = (path, title, hint, scene, guide, link) =>
    `<a href="#${path}" class="village-destination ${path}" style="--scene:url('${themeArt(scene)}')">
      ${themeImage('guide-' + guide)}
      <div><h3>${title}</h3><p>${hint}</p><span>${link} <b aria-hidden="true">→</b></span></div>
    </a>`;
  app.innerHTML = `<section class="couple-matching">
    <div class="couple-heading"><h2>매칭은 솔로 전용이에요</h2><p>커플도 함께 즐길 수 있는 곳을 소개할게요.</p></div>
    <div class="village-destinations">
      ${destination('friends', '싸개팅', '취미가 통하는 친구를 찾아봐요.', 'exterior', 'feed', '친구 찾기')}
      ${destination('board', '익명게시판', '이름 없이 속마음을 나눠요.', 'interior', 'test', '게시판 보기')}
    </div>
  </section>`;
}

export function matchingTabs(active = 'feed') {
  const tabs = [['feed', '맞춤 추천'], ['matches', '매칭 목록'], ['sent', '보낸 관심']];
  const map = active === 'feed' ? '<a class="btn primary" href="#feed/map">추천 맵</a>' : '';
  return `${head('Matching', '매칭', map)}
    <nav class="sub-tabs matching-tabs" aria-label="매칭">
      ${tabs.map(([id, title]) => `<a href="#${id}"${id === active ? ' aria-current="page"' : ''}>${title}</a>`).join('')}
    </nav>`;
}

/** 추천 탭: 테스트 결과로 찾은 추천인 */
export async function feedPage(app) {
  app.innerHTML = loading();
  let feed;
  try {
    feed = await api.get('/recommendations');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const cards = [...feed.items];
  const fresh = takeNew('feed', cards.map(p => p.user_id));
  let cursor = feed.next_cursor;
  const empty = () => {
    const [title, text, action] = EMPTY[feed.empty_reason ?? 'ALL_SEEN'] ?? EMPTY.ALL_SEEN;
    return `<div class="box"><h2>${esc(title)}</h2><p>${esc(text)}</p>${action ? `<a class="btn primary" href="${action[1]}">${esc(action[0])}</a>` : ''}</div>`;
  };
  const card = p => `<article class="card person-card" data-id="${esc(p.user_id)}">${fresh.has(p.user_id) ? badge : ''}<img class="portrait${p.photos?.length ? '' : ' role-emblem'}" src="${esc(cover(p))}" alt="">
      <div class="info"><strong>${esc(p.name)}</strong><small>${esc(place(p))}</small>${p.bio ? `<p class="card-bio">${esc(p.bio)}</p>` : ''}
        ${p.love_character ? `<small>${characterName(p.love_character)} · ${esc(characterTags(p.love_character))}</small>` : ''}
        ${p.value_match_rate != null ? `<p>가치관 일치율 ${p.value_match_rate}%</p>` : ''}
        ${p.reasons.map(r => `<p><small>${esc(r)}</small></p>`).join('')}</div>
      <div class="actions"><button type="button" data-act="more">자세히</button><button type="button" data-act="PASS">넘기기</button>
        <button type="button" data-act="LIKE" class="like">♡ 관심 보내기</button></div></article>`;
  const render = () => {
    app.innerHTML = `${matchingTabs()}
      <p class="muted">서로 관심을 보내면 매칭돼요. 넘긴 상대는 다시 표시되지 않아요.</p>
      ${cards.length ? `<div class="grid">${cards.map(card).join('')}</div>` : empty()}
      ${cursor ? '<div class="flex" style="margin-top:18px"><button type="button" id="more">더 보기</button></div>' : ''}
      <p class="muted">${esc(DISCLAIMER)}</p>`;
    app.querySelectorAll('.person-card').forEach(el => {
      const p = cards.find(x => x.user_id === el.dataset.id);
      const remove = () => {
        cards.splice(cards.indexOf(p), 1);
        render();
      };
      el.querySelector('[data-act=more]').onclick = () => showPerson(p, remove);
      el.querySelectorAll('[data-act=PASS],[data-act=LIKE]').forEach(btn => {
        btn.onclick = () => busy(btn, async () => (await reactTo(p, btn.dataset.act), remove()), el.querySelector('.error') ?? undefined);
      });
    });
    const more = app.querySelector('#more');
    if (more) {
      more.onclick = () =>
        busy(more, async () => {
          const next = await api.get(`/recommendations?cursor=${encodeURIComponent(cursor)}`);
          cards.push(...next.items);
          takeNew('feed', next.items.map(p => p.user_id)).forEach(id => fresh.add(id));
          cursor = next.next_cursor;
          render();
        });
    }
  };
  render();
}

export async function matchesPage(app) {
  app.innerHTML = loading();
  let matches;
  try {
    matches = await api.get('/matches');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const fresh = takeNew('matches', matches.map(m => m.match_id));
  app.innerHTML = `${matchingTabs('matches')}
    ${
      matches.length
        ? `<p class="muted">이름을 눌러 프로필과 연락처를 확인하세요.</p><div class="grid">${matches
            .map(
              m => `<a class="card" href="#match/${m.match_id}">${fresh.has(String(m.match_id)) ? badge : ''}${
                m.partner.love_character ? `<img class="portrait role-emblem" src="${art(m.partner.love_character)}" alt="">` : ''
              }<div class="info"><small>${dateOf(m.created_at)} 매칭</small><strong>${esc(m.partner.name)}</strong>${
                m.partner.love_character ? `<small>${characterName(m.partner.love_character)}</small>` : ''
              }</div></a>`,
            )
            .join('')}</div>`
        : '<div class="box">아직 매칭이 없어요. <a class="btn" href="#feed">추천 보러 가기</a></div>'
    }`;
}

export async function sentPage(app) {
  app.innerHTML = loading();
  let sent;
  try {
    sent = await api.get('/reactions/sent');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const render = () => {
    app.innerHTML = `<div class="narrow">${matchingTabs('sent')}
      <p class="muted">매칭 전까지 조용히 취소할 수 있어요.</p><p class="error"></p>
      ${sent.length ? '' : '<div class="box">보낸 관심이 없어요.</div>'}
      ${sent
        .map(
          (l, i) => `<div class="box flex"><div style="flex:1"><h3>${esc(l.name)}</h3><small>${dateOf(l.created_at)}에 보냄</small></div>
            <button type="button" data-i="${i}">관심 거두기</button></div>`,
        )
        .join('')}</div>`;
    app.querySelectorAll('[data-i]').forEach(btn => {
      btn.onclick = () =>
        busy(btn, async () => {
          const item = sent[Number(btn.dataset.i)];
          await api.del(`/reactions/${encodeURIComponent(item.user_id)}`);
          sent = sent.filter(l => l !== item);
          render();
        }, app.querySelector('.error'));
    });
  };
  render();
}

export async function matchPage(app, id) {
  app.innerHTML = loading();
  let data;
  try {
    data = await api.get(`/matches/${encodeURIComponent(id)}`);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const render = (editing = false) => {
    const p = data.partner;
    app.innerHTML = `<div class="narrow">${head('Match', '매칭된 상대', '<a href="#matches">매칭 목록</a>')}
      <section class="box">${p ? personHtml(p) : '<p>지금은 상대의 프로필을 볼 수 없어요.</p>'}</section>
      <section class="box"><h3>상대의 연락 수단</h3><p>${esc(data.partner_contact ?? '아직 공유하지 않았어요.')}</p>
        <h3>내 연락 수단</h3>${
          data.my_contact && !editing
            ? `<p>${esc(data.my_contact)}</p><div class="flex"><button type="button" id="edit">고치기</button><button type="button" id="unshare">공유 그만하기</button></div>`
            : `<form id="contact"><label>오픈채팅 링크·SNS 등 (100자)<input name="note" maxlength="100" required value="${esc(data.my_contact ?? '')}"></label>
               <label class="check"><input type="checkbox" name="agree" required>이 연락 수단을 상대에게 보여 주는 데 동의해요</label>
               <button class="primary">공유하기</button></form>`
        }<p class="error"></p></section>
      <div class="flex"><a class="btn" href="#report/${esc(id)}">궁합 리포트</a><button type="button" id="end">연결 해제</button>
        ${p ? '<button type="button" id="rep">신고</button><button type="button" id="blk">차단</button>' : ''}</div>
      <p class="muted">연결을 해제해도 누가 끊었는지 상대에게 알리지 않아요.</p></div>`;
    const form = app.querySelector('#contact');
    if (form) {
      form.onsubmit = e => {
        e.preventDefault();
        busy(form.querySelector('button'), async () => {
          data = await api.post(`/matches/${id}/contact`, { contact_note: form.note.value.trim(), agree: form.agree.checked });
          render();
        });
      };
    }
    const edit = app.querySelector('#edit');
    if (edit) {
      edit.onclick = () => render(true);
    }
    const unshare = app.querySelector('#unshare');
    if (unshare) {
      unshare.onclick = () =>
        busy(unshare, async () => {
          await api.del(`/matches/${id}/contact`);
          data = { ...data, my_contact: null };
          render();
        });
    }
    app.querySelector('#end').onclick = () =>
      confirmBox('연결을 끊으면 공유한 연락 수단이 지워지고 다시 되돌릴 수 없어요.', '연결 해제', async () => {
        await api.post(`/matches/${id}/end`);
        location.hash = 'matches';
      });
    if (p) {
      const rb = reportBlock(p.user_id, () => {
        location.hash = 'matches';
      });
      app.querySelector('#rep').onclick = rb.open;
      app.querySelector('#blk').onclick = rb.block;
    }
  };
  render();
}

export async function compatPage(app, id) {
  app.innerHTML = loading();
  let r;
  try {
    r = await api.get(`/matches/${encodeURIComponent(id)}/report`);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const mine = LOVE_TYPES[r.my_love_type ?? ''];
  const partner = LOVE_TYPES[r.partner_love_type ?? ''];
  const same = r.my_love_type === r.partner_love_type;
  const fits = same || mine?.good.includes(r.partner_love_type ?? '');
  app.innerHTML = `<div class="narrow">${head('Compatibility', '궁합 리포트', `<a href="#match/${esc(id)}">돌아가기</a>`)}
    <section class="box"><h3>두 사람의 공통점</h3>${r.value_match_rate != null ? `<p>가치관 일치율 ${r.value_match_rate}%</p>` : ''}
      ${r.reasons.map(x => `<p>${esc(x)}</p>`).join('')}${
    r.value_match_rate == null && !r.reasons.length ? '<p>아직 비교할 답이 적어요. 만나서 서로 물어보세요.</p>' : ''
  }</section>
    ${
      mine && partner
        ? `<section class="box"><h3>사랑의 언어</h3><p>나는 ${esc(mine.label)}, 상대는 ${esc(partner.label)} 유형이에요.</p><p>${
            same
              ? '같은 방식으로 마음을 느껴서 표현이 잘 전해져요.'
              : fits
              ? '표현 방식이 잘 어울리는 편이에요.'
              : `상대에게는 이렇게 해 주면 좋아요: ${esc(partner.tip)}`
          }</p></section>`
        : ''
    }
    ${r.body ? `<section class="box"><h3>AI 궁합 이야기</h3><p class="written">${esc(r.body)}</p></section>` : ''}
    <p class="muted">${esc(DISCLAIMER)}</p></div>`;
}
