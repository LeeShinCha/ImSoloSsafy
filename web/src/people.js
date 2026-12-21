// 추천(관심 보내기·넘기기), 매칭 목록·상세(연락 수단·연결 해제·궁합), 보낸 관심, 신고·차단
import { api, ApiError } from './api.js';
import { CHARACTERS, characterTags } from '../../app/src/content/characters.ts';
import { DISCLAIMER, LOVE_TYPES } from '../../app/src/content/loveTypes.ts';
import { CAMPUSES, DATE_STYLES, labelOf, RELIGIONS, REPORT_REASONS } from '../../app/src/labels.ts';
import { art, busy, characterChip, chips, chosen, closeModal, confirmBox, dateOf, esc, failed, head, loading, modal, toast } from './ui.js';

const EMPTY = {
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

const cover = p => p.photos?.[0]?.url ?? (p.love_character ? art(p.love_character) : '');
const place = p => [p.campus && `${labelOf(CAMPUSES, p.campus)} 캠퍼스`, p.age && `${p.age}세`].filter(Boolean).join(' · ');

/** 추천 카드와 매칭 상세가 함께 쓰는 사람 정보 (본인이 공개한 것만 서버가 보낸다). */
export function personHtml(p) {
  const love = LOVE_TYPES[p.love_language_type ?? ''];
  const facts = [
    ...p.traits.map(t => `${t.label} ${t.value}`),
    p.mbti,
    p.height_cm && `${p.height_cm}cm`,
    p.religion && `종교 ${labelOf(RELIGIONS, p.religion)}`,
  ].filter(Boolean);
  return `${p.photos.length ? p.photos.map((ph, i) => `<img class="profile-art" src="${esc(ph.url)}" alt="${esc(p.name)} 사진 ${i + 1}">`).join('') : ''}
    <h2>${esc(p.name)}, ${esc(p.age)}</h2>${p.campus ? `<small>${esc(labelOf(CAMPUSES, p.campus))} 캠퍼스</small>` : ''}
    ${p.bio ? `<p class="written">${esc(p.bio)}</p>` : ''}${facts.length ? `<p>${esc(facts.join(' · '))}</p>` : ''}
    ${love ? `<p>사랑의 언어: ${esc(love.label)}</p>` : ''}
    ${p.love_character ? `<p>${characterChip(p.love_character)} <small>${esc(characterTags(p.love_character))}</small></p>` : ''}
    ${p.interests.length ? `<p>취미: ${esc(p.interests.join(', '))}</p>` : ''}
    ${p.date_styles.length ? `<p>좋아하는 데이트: ${esc(p.date_styles.map(s => labelOf(DATE_STYLES, s)).join(', '))}</p>` : ''}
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
  let cursor = feed.next_cursor;
  const empty = () => {
    const [title, text, action] = EMPTY[feed.empty_reason ?? 'ALL_SEEN'] ?? EMPTY.ALL_SEEN;
    return `<div class="box"><h2>${esc(title)}</h2><p>${esc(text)}</p>${action ? `<a class="btn primary" href="${action[1]}">${esc(action[0])}</a>` : ''}</div>`;
  };
  const card = p => `<article class="card person-card" data-id="${esc(p.user_id)}"><img class="portrait" src="${esc(cover(p))}" alt="">
      <div class="info"><small>${esc(place(p))}</small><strong>${esc(p.name)}</strong>
        ${p.love_character ? `<small>${esc(CHARACTERS[p.love_character]?.name ?? '')} · ${esc(characterTags(p.love_character))}</small>` : ''}
        ${p.value_match_rate != null ? `<p>가치관 일치율 ${p.value_match_rate}%</p>` : ''}
        ${p.reasons.map(r => `<p><small>${esc(r)}</small></p>`).join('')}</div>
      <div class="actions"><button type="button" data-act="more">자세히</button><button type="button" data-act="PASS">넘기기</button>
        <button type="button" data-act="LIKE" class="like">♡ 관심 보내기</button></div></article>`;
  const render = () => {
    app.innerHTML = `${head('Ideal match', '추천')}
      <p class="muted">관심은 상대에게 알리지 않아요. 서로 관심을 보내면 매칭되고, 매칭 목록에서 상대 프로필을 볼 수 있어요. 넘긴 사람은 다시 나오지 않아요.</p>
      ${cards.length ? `<div class="grid">${cards.map(card).join('')}</div>` : empty()}
      ${cursor ? '<div class="flex" style="margin-top:18px"><button type="button" id="more">더 보기</button></div>' : ''}
      <p class="muted">${esc(DISCLAIMER)}</p>`;
    app.querySelectorAll('.person-card').forEach(el => {
      const p = cards.find(x => x.user_id === el.dataset.id);
      const remove = () => {
        cards.splice(cards.indexOf(p), 1);
        render();
      };
      el.querySelector('[data-act=more]').onclick = () => {
        const rb = reportBlock(p.user_id, () => {
          closeModal();
          remove();
        });
        modal(`${personHtml(p)}${p.value_match_rate != null ? `<p>가치관 일치율 ${p.value_match_rate}%</p>` : ''}
          <p class="muted">${esc(DISCLAIMER)}</p><hr><div class="flex"><button type="button" id="rep">신고</button><button type="button" id="blk">차단</button></div>`);
        document.querySelector('#rep').onclick = rb.open;
        document.querySelector('#blk').onclick = rb.block;
      };
      el.querySelectorAll('[data-act=PASS],[data-act=LIKE]').forEach(btn => {
        btn.onclick = () =>
          busy(btn, async () => {
            try {
              const r = await api.post('/reactions', { target_id: p.user_id, kind: btn.dataset.act });
              if (r.matched && r.match_id != null) {
                modal(`<div class="eyebrow">✧ Matched</div><h2>${esc(p.name)}님과 매칭됐어요!</h2>
                  <p>서로 관심을 보냈어요. 매칭 목록에서 상대 프로필을 보고, 원하면 연락 수단을 공유할 수 있어요.</p>
                  <div class="flex"><a class="btn primary" href="#match/${r.match_id}">프로필 보러 가기</a><button type="button" id="later">나중에</button></div>`);
                document.querySelector('#later').onclick = closeModal;
              } else if (btn.dataset.act === 'LIKE') {
                toast('관심을 보냈어요. 상대에게는 알리지 않아요.');
              }
            } catch (e) {
              if (!(e instanceof ApiError && ['ALREADY_REACTED', 'USER_NOT_FOUND'].includes(e.code))) {
                throw e;
              }
            }
            remove();
          }, el.querySelector('.error') ?? undefined);
      });
    });
    const more = app.querySelector('#more');
    if (more) {
      more.onclick = () =>
        busy(more, async () => {
          const next = await api.get(`/recommendations?cursor=${encodeURIComponent(cursor)}`);
          cards.push(...next.items);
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
  app.innerHTML = `${head('Matches', '매칭', '<a href="#sent">내가 보낸 관심</a>')}
    ${
      matches.length
        ? `<p class="muted">이름을 누르면 상대 프로필과 연락 수단을 볼 수 있어요.</p><div class="grid">${matches
            .map(
              m => `<a class="card" href="#match/${m.match_id}">${
                m.partner.love_character ? `<img class="portrait" src="${art(m.partner.love_character)}" alt="">` : ''
              }<div class="info"><small>${dateOf(m.created_at)} 매칭</small><strong>${esc(m.partner.name)}</strong>${
                m.partner.love_character ? `<small>${esc(CHARACTERS[m.partner.love_character]?.name ?? '')}</small>` : ''
              }</div></a>`,
            )
            .join('')}</div>`
        : '<div class="box">아직 매칭이 없어요. 서로 관심을 보내면 여기에 보여요. <a class="btn" href="#feed">추천 보러 가기</a></div>'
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
    app.innerHTML = `<div class="narrow">${head('Hearts', '내가 보낸 관심', '<a href="#matches">매칭</a>')}
      <p class="muted">매칭되기 전까지 거둘 수 있어요. 상대에게 알리지 않아요.</p><p class="error"></p>
      ${sent.length ? '' : '<div class="box">보낸 관심이 없어요.</div>'}
      ${sent
        .map(
          l => `<div class="box flex"><div style="flex:1"><h3>${esc(l.name)}</h3><small>${dateOf(l.created_at)}에 보냄</small></div>
            <button type="button" data-id="${esc(l.user_id)}">관심 거두기</button></div>`,
        )
        .join('')}</div>`;
    app.querySelectorAll('[data-id]').forEach(btn => {
      btn.onclick = () =>
        busy(btn, async () => {
          await api.del(`/reactions/${encodeURIComponent(btn.dataset.id)}`);
          sent = sent.filter(l => l.user_id !== btn.dataset.id);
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
