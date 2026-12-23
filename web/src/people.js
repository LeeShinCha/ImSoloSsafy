// 추천(관심 보내기·넘기기), 매칭 목록·상세(연락 수단·연결 해제·궁합), 보낸 관심, 신고·차단
import { api, ApiError } from './api.js';
import { characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER, LOVE_TYPES } from '../../app/src/content/loveTypes.ts';
import { CAMPUSES, DATE_STYLES, labelOf, RELIGIONS, REPORT_REASONS } from '../../app/src/labels.ts';
import { badge, showMatched, takeNew } from './news.js';
import { art, busy, characterChip, chips, chosen, closeModal, confirmBox, dateOf, empty, esc, failed, head, icon, loading, modal, sideLink, toast } from './ui.js';

export const EMPTY = {
  NOT_JOINED: ['매칭에 참여해 보세요', '준비할 것을 하나씩 알려 드릴게요.', ['참여 준비하기', '#join']],
  PAUSED: ['잠시 쉬는 중이에요', '다시 시작하면 추천을 받을 수 있어요.', ['설정 열기', '#me/ideal']],
  NOT_READY: ['확인할 것이 남아 있어요', '필요한 항목을 채우면 다시 추천을 받을 수 있어요.', ['남은 항목 보기', '#join']],
  PREPARING: ['추천을 준비하고 있어요', '10분쯤 뒤에 다시 확인해 주세요.'],
  NO_CANDIDATES: [
    '조건에 맞는 사람이 아직 없어요',
    '이상형의 ‘제외’나 나이·캠퍼스 조건을 줄이면 더 많은 사람을 만날 수 있어요.',
    ['조건 보기', '#me/ideal'],
  ],
  ALL_SEEN: ['오늘 추천을 모두 봤어요', '새로운 사람이 참여하면 여기에 보여 드릴게요.'],
};

/** 얼굴 자리에 쓸 그림. 사진이 없으면 연애 캐릭터를 보여 준다. */
export const cover = p => p.photos?.[0]?.url ?? art(p.love_character ?? undefined);
export const matchRate = p => (p.value_match_rate != null ? `가치관 일치율 ${p.value_match_rate}%` : '');

const nameHtml = (p, tag = 'h2') =>
  `<${tag} class="person-name" tabindex="-1">${esc(p.name)} <span>${p.age}<span class="sr-only">세</span></span></${tag}>
   <p class="person-place">${[p.campus && `${esc(labelOf(CAMPUSES, p.campus))} 캠퍼스`, matchRate(p) && `<b>${matchRate(p)}</b>`].filter(Boolean).join(' · ')}</p>`;

/** 사진과 이름 아래에 오는 소개 (본인이 공개한 것만 서버가 보낸다, F1-02). */
function aboutHtml(p) {
  const facts = [
    ['취미', p.interests.join(', ')],
    ['데이트', p.date_styles.map(s => labelOf(DATE_STYLES, s)).join(', ')],
    ['생활', p.traits.map(t => `${t.label} ${t.value}`).join(' · ')],
    ['MBTI', p.mbti],
    ['키', p.height_cm && `${p.height_cm}cm`],
    ['종교', p.religion && labelOf(RELIGIONS, p.religion)],
    ['SNS', p.sns_handle],
  ].filter(([, value]) => value);
  return `${p.bio ? `<p class="person-bio written">${esc(p.bio)}</p>` : ''}
    ${p.reasons?.length ? `<ul class="person-reasons">${p.reasons.map(r => `<li>${icon('check')}${esc(r)}</li>`).join('')}</ul>` : ''}
    ${facts.length ? `<dl class="person-facts">${facts.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>` : ''}
    ${p.hashtags.length ? `<p class="tags">${esc(p.hashtags.map(t => `#${t}`).join(' '))}</p>` : ''}
    ${p.love_character ? `<p class="person-type">${characterChip(p.love_character)}<small>${esc(characterTags(p.love_character))}</small></p>` : ''}`;
}

/** 사진 여러 장은 옆으로 넘겨 본다. */
const photosHtml = p =>
  `<div class="person-photos${p.photos?.length > 1 ? ' many' : ''}"${p.photos?.length > 1 ? ` tabindex="0" role="group" aria-label="${esc(p.name)} 사진 ${p.photos.length}장"` : ''}>${
    p.photos?.length
      ? p.photos.map((ph, i) => `<img src="${esc(ph.url)}" alt="${esc(p.name)} 사진 ${i + 1}">`).join('')
      : `<img class="drawn" src="${art(p.love_character ?? undefined)}" alt="">`
  }</div>`;

export const personHtml = p => `${photosHtml(p)}${nameHtml(p)}${aboutHtml(p)}`;

const reactBar = (likeLabel = '관심 보내기') =>
  `<div class="react-bar"><button type="button" id="pass" class="pass" aria-label="넘기기">${icon('close')}</button><button type="button" id="like" class="love">${icon('heart')}${esc(
    likeLabel,
  )}</button></div>`;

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
      showMatched(p.name, r.match_id, cover(p));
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
  modal(`<div class="person">${personHtml(p)}<p class="error"></p>
    <p class="muted">${esc(DISCLAIMER)}</p><div class="person-safety"><button type="button" id="rep" class="quiet">신고</button><button type="button" id="blk" class="quiet">차단</button></div>
    ${act ? reactBar(likeLabel) : ''}</div>`);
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

/** 연애 추천과 친구 찾기(구현점 2, 친구 소개도 그 안에 있다). 커플은 친구 찾기만 쓴다. */
export const feedTabs = (sub, couple) => {
  if (couple) return head('친구 찾기');
  return `<div class="tab-head"><h1 class="sr-only">추천</h1><nav class="sub-tabs" aria-label="추천 종류">${[['', '추천'], ['friends', '친구 찾기']]
    .map(([k, l]) => `<a href="#feed${k ? `/${k}` : ''}"${k === (sub ?? '') ? ' aria-current="page"' : ''}>${l}</a>`)
    .join('')}</nav>${sideLink('#feed/map', '맵', 'map')}</div>`;
};

const still = matchMedia('(prefers-reduced-motion: reduce)');
/** 관심이면 하트가 뛰며 오른쪽으로, 넘기면 왼쪽으로 사라진다. */
async function leave(card, kind) {
  if (still.matches || !card.animate) return;
  const side = kind === 'LIKE' ? 1 : -1;
  if (kind === 'LIKE') {
    card.querySelector('.person-photos').insertAdjacentHTML('beforeend', `<span class="heart-pop" aria-hidden="true">${icon('heart')}</span>`);
    await new Promise(done => setTimeout(done, 260));
  }
  await card
    .animate([{ translate: '0 0', rotate: '0deg', opacity: 1 }, { translate: `${side * 45}% 0`, rotate: `${side * 6}deg`, opacity: 0 }], { duration: 240, easing: 'cubic-bezier(.5, 0, .9, .5)', fill: 'forwards' })
    .finished.catch(() => {});
}

/** 추천 탭. 위에서 얼굴을 고르고 아래에서 한 사람씩 크게 본다. 넘기지 않아도 다른 사람을 볼 수 있다. */
export async function feedPage(app, first) {
  app.innerHTML = loading();
  let feed;
  try {
    feed = await api.get('/recommendations');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const people = [...feed.items];
  const fresh = takeNew('feed', people.map(p => p.user_id));
  let cursor = feed.next_cursor;
  let now = people.find(p => String(p.user_id) === first) ?? people[0];
  const more = button =>
    busy(button, async () => {
      const next = await api.get(`/recommendations?cursor=${encodeURIComponent(cursor)}`);
      people.push(...next.items);
      takeNew('feed', next.items.map(p => p.user_id)).forEach(id => fresh.add(id));
      cursor = next.next_cursor;
      now ??= people[0];
      render();
    });
  const facesHtml = () => `<div class="faces strip" role="group" aria-label="추천인 고르기">${people
    .map(
      p => `<button type="button" data-face="${esc(p.user_id)}" aria-pressed="${p === now}"><span class="face"><img src="${esc(cover(p))}" alt="">${
        fresh.has(String(p.user_id)) ? badge : ''
      }</span>${esc(p.name)}</button>`,
    )
    .join('')}${cursor ? `<button type="button" id="more"><span class="face">${icon('next')}</span>더 보기</button>` : ''}</div>`;
  const render = (focus = false) => {
    const [title, text, action] = EMPTY[feed.empty_reason ?? 'ALL_SEEN'] ?? EMPTY.ALL_SEEN;
    app.innerHTML = `${feedTabs()}${
      now
        ? `${facesHtml()}<article class="person person-card">${photosHtml(now)}<div class="person-body">${nameHtml(now)}${aboutHtml(now)}<p class="error"></p>
          <p class="muted">관심은 상대에게 알리지 않아요. 서로 관심을 보내면 매칭되고, 매칭 목록에서 상대 프로필을 볼 수 있어요. 넘긴 사람은 다시 나오지 않아요.</p>
          <p class="muted">${esc(DISCLAIMER)}</p>
          <div class="person-safety"><button type="button" id="rep" class="quiet">신고</button><button type="button" id="blk" class="quiet">차단</button></div></div>${reactBar()}</article>`
        : `${empty(title, text, action)}${cursor ? '<div class="center"><button type="button" id="more">더 보기</button></div>' : ''}<p class="muted">${esc(DISCLAIMER)}</p>`
    }`;
    const moreButton = app.querySelector('#more');
    if (moreButton) moreButton.onclick = () => more(moreButton);
    if (!now) return;
    const strip = app.querySelector('.faces');
    const picked = strip.querySelector('[aria-pressed="true"]');
    strip.scrollLeft = picked.offsetLeft - strip.offsetLeft - (strip.clientWidth - picked.offsetWidth) / 2;
    strip.querySelectorAll('[data-face]').forEach(button => {
      button.onclick = () => {
        now = people.find(p => String(p.user_id) === button.dataset.face);
        fresh.delete(button.dataset.face);
        const at = strip.scrollLeft;
        render();
        app.querySelector('.faces').scrollLeft = at;
        app.querySelector('.faces [aria-pressed="true"]').focus({ preventScroll: true });
      };
    });
    if (focus) {
      const card = app.querySelector('.person-card');
      card.animate?.([{ opacity: 0, translate: '0 14px' }, { opacity: 1, translate: '0 0' }], { duration: still.matches ? 0 : 220, easing: 'ease-out' });
      app.querySelector('.person-name').focus({ preventScroll: true });
      scrollTo(0, 0);
    }
    const p = now;
    const gone = () => {
      const at = people.indexOf(p);
      people.splice(at, 1);
      now = people[at] ?? people[at - 1];
      if (!app.isConnected) return;
      render(true);
      if (!now && cursor) more(app.querySelector('#more'));
    };
    const rb = reportBlock(p.user_id, gone);
    app.querySelector('#rep').onclick = rb.open;
    app.querySelector('#blk').onclick = rb.block;
    for (const [id, kind] of [['#pass', 'PASS'], ['#like', 'LIKE']]) {
      const button = app.querySelector(id);
      button.onclick = () =>
        busy(button, async () => {
          app.querySelectorAll('.react-bar button').forEach(b => (b.disabled = true));
          try {
            await reactTo(p, kind);
          } catch (e) {
            app.querySelectorAll('.react-bar button').forEach(b => (b.disabled = false));
            throw e;
          }
          if (!document.querySelector('dialog[open]')) await leave(app.querySelector('.person-card'), kind);
          gone();
        }, app.querySelector('.person-body .error'));
    }
  };
  render();
}

const matchTabs = on => `<div class="tab-head"><h1 class="sr-only">${on === 'sent' ? '내가 보낸 관심' : '매칭'}</h1><nav class="sub-tabs" aria-label="매칭 종류">${[['matches', '매칭'], ['sent', '내가 보낸 관심']]
  .map(([k, l]) => `<a href="#${k}"${k === on ? ' aria-current="page"' : ''}>${l}</a>`)
  .join('')}</nav></div>`;

/** 매칭 목록에서 이름 아래에 보여 줄 한 줄: 받은 연락 수단 > 내가 보낸 것 > 소개 */
const lastLine = d => {
  if (!d.partner) return '지금은 상대의 프로필을 볼 수 없어요';
  if (d.partner_contact) return `연락 수단: ${d.partner_contact}`;
  if (d.my_contact) return '내 연락 수단을 보냈어요';
  return d.partner.bio || '먼저 연락 수단을 건네 보세요';
};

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
  app.innerHTML = `<div class="narrow">${matchTabs('matches')}${
    matches.length
      ? matches
          .map(
            m => `<a class="row chat-row" href="#match/${m.match_id}" data-match="${m.match_id}"><span class="face"><img src="${art(m.partner.love_character ?? undefined)}" alt="">${
              fresh.has(String(m.match_id)) ? badge : ''
            }</span><span class="chat-row-text"><strong>${esc(m.partner.name)}</strong><small data-last></small></span><time datetime="${esc(m.created_at)}">${dateOf(m.created_at)}</time></a>`,
          )
          .join('')
      : empty('아직 매칭이 없어요', '서로 관심을 보내면 여기에 보여요.', ['추천 보러 가기', '#feed'])
  }</div>`;
  // 얼굴과 마지막 한 줄은 상세에만 있어서, 목록을 먼저 그리고 몇 개씩 채운다
  for (let i = 0; i < matches.length && app.isConnected; i += 4) {
    await Promise.all(
      matches.slice(i, i + 4).map(async m => {
        const d = await api.get(`/matches/${m.match_id}`).catch(() => null);
        const line = app.querySelector(`[data-match="${m.match_id}"]`);
        if (!d || !line) return;
        line.querySelector('[data-last]').textContent = lastLine(d);
        if (d.partner) line.querySelector('img').src = cover(d.partner);
      }),
    );
  }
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
    app.innerHTML = `<div class="narrow">${matchTabs('sent')}
      <p class="error"></p>
      ${sent.length ? '<p class="muted">매칭되기 전까지 거둘 수 있어요. 거둬도 상대에게 알리지 않아요.</p>' : empty('보낸 관심이 없어요', '마음에 드는 사람에게 관심을 보내 보세요. 상대에게는 알리지 않아요.', ['추천 보러 가기', '#feed'])}
      ${sent
        .map(
          (l, i) => `<div class="row"><span class="sent-heart">${icon('heart')}</span><span class="chat-row-text"><strong>${esc(l.name)}</strong><small>${dateOf(l.created_at)}에 보냄</small></span>
            <button type="button" data-i="${i}" aria-label="${esc(l.name)}에게 보낸 관심 거두기">거두기</button></div>`,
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
    const shared = data.my_contact && !editing;
    app.innerHTML = `${head('매칭된 상대', ['#matches', '매칭 목록'], { side: sideLink(`#report/${esc(id)}`, '궁합 리포트') })}
      <article class="person person-card">${p ? photosHtml(p) : ''}<div class="person-body">
      ${p ? nameHtml(p) : '<p>지금은 상대의 프로필을 볼 수 없어요.</p>'}
      <section class="contact" aria-labelledby="contactTitle"><h3 id="contactTitle">연락 수단</h3>
        <p class="bubble${data.partner_contact ? '' : ' waiting'}"><span class="sr-only">상대의 연락 수단: </span>${esc(data.partner_contact ?? '아직 공유하지 않았어요.')}</p>
        ${
          shared
            ? `<p class="bubble mine"><span class="sr-only">내 연락 수단: </span>${esc(data.my_contact)}</p><div class="bubble-tools"><button type="button" id="edit" class="quiet">고치기</button><button type="button" id="unshare" class="quiet">공유 그만하기</button></div>`
            : `<form id="contact"><label>내 연락 수단 <small>오픈채팅 링크·SNS 등 (100자)</small><input name="note" maxlength="100" required value="${esc(data.my_contact ?? '')}"></label>
               <label class="check"><input type="checkbox" name="agree" required>이 연락 수단을 상대에게 보여 주는 데 동의해요</label>
               <button class="love wide">공유하기</button></form>`
        }<p class="error"></p></section>
      ${p ? aboutHtml(p) : ''}
      <div class="person-safety"><button type="button" id="end" class="quiet">연결 해제</button>
        ${p ? '<button type="button" id="rep" class="quiet">신고</button><button type="button" id="blk" class="quiet">차단</button>' : ''}</div>
      <p class="muted">연결을 해제해도 누가 끊었는지 상대에게 알리지 않아요.</p></div></article>`;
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
  app.innerHTML = `<div class="narrow">${head('궁합 리포트', [`#match/${esc(id)}`, '돌아가기'])}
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
