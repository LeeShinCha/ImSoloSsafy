// 마이페이지, 매칭 참여, 프로필·특성·이상형 편집, 계정 설정
import { api, ApiError, tokens } from './api.js';
import {
  CAMPUSES,
  CONSENT_WITHDRAW_NOTE,
  CONSENTS,
  MATCHING_CONSENTS,
  DATE_STYLES,
  GENDERS,
  LEVELS,
  PRIORITY_FACTORS,
  RELIGIONS,
  SNS_AUDIENCES,
  snsAudiences,
  snsVisibility,
  labelOf,
  priorityOrder,
} from '../../app/src/labels.ts';
import { allPicks, allRows, excludedCount, ruleOf } from '../../app/src/idealRules.ts';
import { profileOptions, editBasics } from './welcome-profile.js';
import { memberKey } from './news.js';
import { feedPage } from './people.js';
import { journey } from './journey.js';
import { busy, chips, chosen, confirmBox, esc, failed, head, loading, returnFromEditor, toast } from './ui.js';

const MY_CONSENTS = MATCHING_CONSENTS; // 구현점 1에서 쓰는 선택 동의 (동의 관리에 늘 보인다)
const withdrawnNow = new Set(); // 이 화면에서 방금 철회한 동의 → '다시 동의하기'
const REVIEW = {
  PENDING: '운영자 확인 중이에요. 승인되면 다른 사람에게 보여요.',
  APPROVED: '공개 중이에요.',
  REJECTED: '공개할 수 없는 사진이에요. 다른 사진을 올려 주세요.',
};
const agreedSet = list => new Set(list.filter(c => c.agreed).map(c => c.kind));
const agree = kind => api.post('/me/consents', { kind });
const back = (fromJoin = false) => fromJoin ? '<a class="editor-back" href="#join">‹ 매칭 참여</a>' : '<a href="#me">‹ 마이페이지</a>';

export async function mePage(app) {
  app.innerHTML = loading();
  const [settings, { relation }] = await Promise.all([api.get('/me/match-settings'), journey()]);
  const couple = relation === 'COUPLE';
  const status = settings.mode !== 'MATCHING' ? '미참여' : settings.paused ? '쉬는 중' : '참여 중';
  const row = (page, title, hint = '') =>
    `<a href="#${page}">${title}<small>${hint}</small><span aria-hidden="true">›</span></a>`;
  app.innerHTML = `<div class="narrow my-page">${head('My page', '마이페이지')}
    <div class="box member-status">
      <div><strong>${couple ? '커플' : relation === 'SOLO' ? '솔로' : '상태 선택'}</strong>
        <a href="#start/relation">상태 변경</a></div>
      ${couple ? '<a class="btn primary" href="#friends">싸개팅</a>' : missingMatchSections(settings).length
        ? '<a class="btn primary" href="#join">매칭 참여하기</a>' : settings.mode !== 'MATCHING'
        ? '<a class="btn primary" href="#join/confirm">매칭 참여하러 가기</a>' : `<a class="btn" href="#feed">매칭 · ${status}</a>`}
    </div>
    <nav class="box menu" aria-label="나의 정보">
      ${row('me/profile', '프로필', '사진 · 기본 정보')}
      ${row('me/traits', '내 특성')}
      ${row('values', '가치관 테스트')}
      ${row('test', '내 성향 테스트', '캐릭터')}
      ${row('manual', '나의 연애 사용설명서')}
    </nav>
    ${couple ? '' : `<nav class="box menu" aria-label="매칭 조건">
      ${row('me/ideal', '이상형')}
      ${row('me/top5', '이상형 우선순위')}
    </nav>`}
  </div>`;
}

export async function settingsPage(app, onSignedOut) {
  app.innerHTML = loading();
  const [consents, sanctions, { relation }] = await Promise.all([api.get('/me/consents'), api.get('/me/sanctions'), journey()]);
  const agreedNow = agreedSet(consents);
  // 숨긴 특성에 관한 기존 동의는 언제든 철회할 수 있어야 한다.
  const visibleConsents = MY_CONSENTS.filter(kind =>
    relation !== 'COUPLE' || kind !== 'SENSITIVE_RELIGION' || agreedNow.has(kind));
  app.innerHTML = `<div class="narrow settings-page">${head('Settings', '설정')}
    ${sanctions
      .filter(s => s.active)
      .map(
        s => `<div class="box"><h3>이용 제한 중</h3><p>${esc(s.reason)}</p><small>${
          s.ends_at ? `${new Date(s.ends_at).toLocaleDateString('ko-KR')}까지` : '기간이 정해지지 않았어요'
        }</small></div>`,
      )
      .join('')}
    <div class="box menu"><a href="#privacy">개인정보 처리방침<small></small>›</a></div>
    <div class="box"><h3>동의 관리</h3>${visibleConsents.map(kind => {
      const name = esc(CONSENTS[kind] ?? kind);
      return agreedNow.has(kind)
        ? `<div class="consent-row"><span>${name} · 동의함</span><button type="button" data-withdraw="${esc(kind)}">동의 철회</button></div>`
        : `<div class="consent-row"><span>${name} · 동의 안 함</span><button type="button" class="primary" data-agree="${esc(kind)}">${
            withdrawnNow.has(kind) ? '다시 동의하기' : '동의하기'
          }</button></div>`;
    }).join('')}</div>
    <div class="flex"><button type="button" id="logout">로그아웃</button><button type="button" id="leave">회원 탈퇴</button></div><p class="error"></p></div>`;
  app.querySelectorAll('[data-withdraw]').forEach(btn => {
    const kind = btn.dataset.withdraw;
    btn.onclick = () =>
      confirmBox(
        `${CONSENTS[kind] ?? kind} 동의를 거두면 이 동의로 쓰던 기능이 바로 멈춰요. ${CONSENT_WITHDRAW_NOTE[kind] ?? '관련 정보가 지워질 수 있어요.'}`,
        '철회하기',
        async () => {
          await api.del(`/me/consents/${kind}`);
          withdrawnNow.add(kind);
          toast('동의를 철회했어요.');
          settingsPage(app, onSignedOut);
        },
      );
  });
  app.querySelectorAll('[data-agree]').forEach(btn => {
    btn.onclick = () =>
      busy(btn, async () => {
        await agree(btn.dataset.agree);
        withdrawnNow.delete(btn.dataset.agree);
        toast('동의했어요.');
        settingsPage(app, onSignedOut);
      });
  });
  app.querySelector('#logout').onclick = e =>
    busy(e.currentTarget, async () => {
      const pair = tokens.get();
      if (pair) {
        await api.post('/auth/logout', { refresh: pair.refresh }).catch(() => {});
      }
      tokens.clear();
      onSignedOut();
    });
  app.querySelector('#leave').onclick = () =>
    confirmBox('프로필, 사진, 테스트 결과, 매칭이 모두 바로 지워지고 되돌릴 수 없어요.', '모두 지우고 탈퇴', async () => {
      await api.del('/me');
      tokens.clear();
      onSignedOut();
    });
}

const STEPS = {
  ADULT: ['성인 확인', null, '연애 매칭은 연 나이 19세부터 참여할 수 있어요.'],
  PROFILE: ['프로필 만들기', '#me/profile'],
  INTERESTS: ['취미 고르기', '#me/profile'],
  SECOND_PHOTO: ['승인된 사진이 두 장 필요해요', '#me/profile'],
  PRIMARY_PHOTO: ['사진 올리기', '#me/profile'],
  PHOTO_REVIEW: ['사진 확인', null, '사진 승인 후 참여할 수 있어요.'],
  LOVE_LANGUAGE: ['사랑의 언어 테스트', '#love-test/RECEIVE'],
};
function matchSections(settings) {
  const missing = settings.missing;
  return [
    ['me/traits', '내 특성', missing.includes('TRAIT_EXTRA') ? '흡연·음주 외 1개 이상' : '흡연·음주 선택', missing.some(m => m.startsWith('TRAIT_'))],
    ['me/ideal', '이상형', '만나고 싶은 사람 · 원하는 특성', missing.includes('WANT_GENDERS')],
    ['values', '가치관 테스트', '모든 문항에 답하기', missing.includes('VALUES')],
  ];
}

export function missingMatchSections(settings) {
  return matchSections(settings).filter(([, , , needed]) => needed);
}

export async function joinPage(app, confirm = false, settings) {
  const s = settings ?? await api.get('/me/match-settings');
  if (!app.isConnected) return;
  const sections = matchSections(s);
  const done = sections.filter(([, , , needed]) => !needed).length;
  const title = head('Matching', '매칭 참여');
  const checklist = `<div class="join-progress">
      <strong>${done === sections.length ? '작성 완료' : '매칭 전에 작성해 주세요'}</strong>
      <span>${done} / ${sections.length}</span></div>
    <nav class="box menu join-guides" aria-label="매칭 필수 항목">
      ${sections.map(([path, label, hint, needed]) =>
        `<a href="#${path}/join" class="${needed ? 'pending' : 'done'}">
          <div>${label}${needed ? `<small>${hint}</small>` : ''}</div>
          <strong>${needed ? '작성하기' : '<i aria-hidden="true">✓</i> 완료'}</strong><span aria-hidden="true">›</span>
        </a>`
      ).join('')}
    </nav>`;
  if (done < sections.length) {
    app.innerHTML = `<div class="narrow">${title}${checklist}</div>`;
    return;
  }
  if (s.mode === 'MATCHING') return location.replace('#feed');
  const ready = s.missing.length === 0;
  const consentNeeded = s.missing.includes('DATING_ADULT_CONSENT') && !s.missing.includes('ADULT');
  const steps = s.missing.filter(m => m !== 'DATING_ADULT_CONSENT').map(m => STEPS[m] ?? ['프로필 확인', '#me/profile']);
  app.innerHTML = `<div class="narrow join-entry">${title}${!confirm && !settings ? checklist : ''}
    ${ready ? '<button type="button" id="start" class="primary">매칭 참여하러 가기</button><p class="error"></p>'
      : !confirm ? '<a href="#join/confirm" class="btn primary">매칭 참여하러 가기</a>'
      : `${steps.length ? `<div class="box"><ul class="todo">${steps.map(([label, href, wait]) =>
        `<li>${href ? `<a href="${href}">${esc(label)}</a>` : `<strong>${esc(label)}</strong> <small>${esc(wait)}</small>`}</li>`
      ).join('')}</ul></div>` : ''}
      ${consentNeeded ? `<div class="box"><p>성인이며, 다른 참여자에게 이름·나이·사진과 공개 프로필을 보여 주고 추천받는 데 동의해요.</p>
        <button type="button" id="consent" class="primary">동의하고 계속</button><p class="error"></p></div>` : ''}`}
    </div>`;
  const consent = app.querySelector('#consent');
  if (consent) {
    consent.onclick = () =>
      busy(consent, async () => {
        await agree('DATING_ADULT');
        await joinPage(app, true);
      });
  }
  const start = app.querySelector('#start');
  if (start) start.onclick = e =>
    busy(e.currentTarget, async () => {
      await api.put('/me/match-settings', {
        mode: 'MATCHING',
        paused: false,
        want_genders: s.want_genders,
        age_min: s.age_min,
        age_max: s.age_max,
        match_campuses: s.match_campuses,
        exclude_same_class: s.exclude_same_class,
      });
      if (!app.isConnected) return;
      if (location.hash === '#feed') await feedPage(app);
      else location.hash = 'feed';
    }, app.querySelector('.join-entry .error'));
}

async function photoSection(root) {
  const box = root.querySelector('#photos');
  const [photos, consents] = await Promise.all([api.get('/me/photos'), api.get('/me/consents')]);
  const agreed = agreedSet(consents).has('PHOTO_PROCESSING');
  box.innerHTML = `<h3>사진</h3><small>2~6장 · 선택 즉시 저장 · 매칭 전에는 대표 사진만 공개</small>
    ${agreed ? '' : '<p>사진은 운영자가 확인한 뒤 공개돼요. 사진을 저장하고 확인하는 데 동의해 주세요.</p><button type="button" id="photoConsent" class="primary">동의하고 계속</button>'}
    <div class="photo-grid">${photos
      .map(
        p => `<figure><img src="${esc(p.thumb_url || p.url)}" alt="내 사진"><figcaption><strong>${p.is_primary ? '대표 사진' : '추가 사진'}</strong><br>
        <small>${esc(REVIEW[p.review_status] ?? p.review_status)}</small><div class="flex">${
          p.is_primary ? '' : `<button type="button" data-primary="${p.id}">대표로</button>`
        }<button type="button" data-del="${p.id}">삭제</button></div></figcaption></figure>`,
      )
      .join('')}</div>${photos.length ? '' : '<p>아직 올린 사진이 없어요.</p>'}
    ${agreed ? '<label class="btn" style="display:inline-block">사진 고르기<input type="file" id="file" accept="image/jpeg,image/png,image/webp" hidden></label>' : ''}
    <p class="error"></p>`;
  const err = box.querySelector('.error');
  const again = () => photoSection(root);
  const c = box.querySelector('#photoConsent');
  if (c) {
    c.onclick = () => busy(c, async () => (await agree('PHOTO_PROCESSING'), again()), err);
  }
  box.querySelectorAll('[data-primary]').forEach(b => {
    b.onclick = () => busy(b, async () => (await api.post(`/me/photos/${b.dataset.primary}/primary`), again()), err);
  });
  box.querySelectorAll('[data-del]').forEach(b => {
    b.onclick = () => busy(b, async () => (await api.del(`/me/photos/${b.dataset.del}`), again()), err);
  });
  const file = box.querySelector('#file');
  if (file) {
    file.onchange = () =>
      busy(null, async () => {
        const f = file.files?.[0];
        if (!f) {
          return;
        }
        if (f.size > 5 * 1024 * 1024) {
          throw new ApiError('VALIDATION_ERROR', '사진은 5MB까지 올릴 수 있어요.', 422);
        }
        const form = new FormData();
        form.append('file', f, f.name);
        toast('올리는 중이에요…');
        await api.post('/me/photos', undefined, { form });
        again();
      }, err);
  }
}

export async function profilePage(app) {
  app.innerHTML = loading();
  let profile;
  let interests;
  let info;
  let limits;
  let consents;
  try {
    [profile, interests, consents, info, limits] = await Promise.all([
      api.get('/me/profile').catch(e => {
        if (e instanceof ApiError && e.code === 'PROFILE_NOT_FOUND') {
          return null;
        }
        throw e;
      }),
      api.get('/interests'),
      api.get('/me/consents'),
      api.get('/me/basics'),
      profileOptions(),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const p = profile ?? {};
  const couple = (await journey()).relation === 'COUPLE';
  const religionOk = agreedSet(consents).has('SENSITIVE_RELIGION');
  app.innerHTML = `<div class="narrow">${head('My profile', '프로필', back())}
    ${profile ? `<p>${esc(profile.name)} · ${esc(labelOf(CAMPUSES, profile.campus))}</p>` : ''}
    <section class="box" id="photos">${loading()}</section>
    <form class="box" id="profileForm">
      <div class="fields profile-basics"></div>
      <label>소개글 <small>300자 이내</small><textarea rows="4" name="bio" maxlength="300">${esc(p.bio)}</textarea></label>
      <label>취미 <small>매칭 시 1개 이상</small></label>
      ${chips('interests', interests.map(i => [i.id, i.name]), p.interest_ids ?? [])}
      <label>좋아하는 활동</label>${chips('dates', DATE_STYLES, p.date_styles ?? [])}
      <div class="fields">
        <label>해시태그 <small>띄어쓰기로 나눠 5개까지</small><input name="tags" value="${esc((p.hashtags ?? []).join(' '))}"></label>
        <label>MBTI (선택)<input name="mbti" maxlength="4" value="${esc(p.mbti)}"></label>
        ${couple ? '' : `<label>키 (선택, cm)<input name="height" type="number" min="130" max="220" value="${esc(p.height_cm)}"></label>
        <label>SNS 아이디 (선택)<input name="sns" maxlength="60" value="${esc(p.sns_handle)}"></label>`}
      </div>
      ${couple ? '' : `<label>SNS를 보여 줄 사람 <small>복수 선택 · 미선택 시 비공개</small></label>${chips(
        'snsv',
        SNS_AUDIENCES,
        snsAudiences(p.sns_visibility),
      )}
      <label>종교 (선택)</label>${
        religionOk
          ? chips('religion', RELIGIONS, p.religion ? [p.religion] : [], true)
          : '<p><small>종교는 민감정보라서 따로 동의를 받아요. 적으면 추천 카드에 보이고, 동의를 거두면 바로 지워져요.</small></p><button type="button" id="religionConsent">동의하고 종교 적기</button>'
      }`}
      <label class="check"><input type="checkbox" name="hide" ${p.hide_campus ? 'checked' : ''}>추천 카드에서 내 캠퍼스 숨기기</label>
      <small>이름·나이 공개 / 반·이메일 비공개</small>
      <p class="error"></p><button class="primary">저장</button></form></div>`;
  photoSection(app).catch(e => {
    app.querySelector('#photos').innerHTML = failed(e);
  });
  const rc = app.querySelector('#religionConsent');
  if (rc) {
    rc.onclick = () => busy(rc, async () => (await agree('SENSITIVE_RELIGION'), profilePage(app)));
  }
  const saveBasics = editBasics(app.querySelector('#profileForm'), info, limits);
  app.querySelector('#profileForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button.primary'), async () => {
      await saveBasics();
      await api.put('/me/profile', {
        bio: f.bio.value.trim() || null,
        hide_campus: f.hide.checked,
        interest_ids: chosen('interests', f).map(Number),
        mbti: f.mbti.value.trim().toUpperCase() || null,
        // 커플에게 숨긴 기존 값은 다른 항목을 저장해도 지우지 않는다.
        religion: couple ? p.religion : religionOk ? chosen('religion', f)[0] ?? null : null,
        height_cm: couple ? p.height_cm : f.height.value ? Number(f.height.value) : null,
        sns_handle: couple ? p.sns_handle : f.sns.value.trim() || null,
        sns_visibility: couple ? p.sns_visibility : snsVisibility(chosen('snsv', f)),
        date_styles: chosen('dates', f),
        hashtags: f.tags.value
          .split(/[\s,]+/)
          .map(t => t.replace(/^#/, ''))
          .filter(Boolean),
      });
      toast('프로필을 저장했어요.');
      location.hash = 'me';
    });
  };
}

export async function traitsPage(app, fromJoin = false) {
  app.innerHTML = loading();
  let factors;
  let mine;
  let consents;
  try {
    [factors, mine, consents] = await Promise.all([api.get('/traits'), api.get('/me/traits'), api.get('/me/consents')]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const agreed = agreedSet(consents);
  const couple = (await journey()).relation === 'COUPLE';
  if (couple) factors = factors.filter(f => !['RELIGION', 'HEIGHT', 'SNS'].includes(f.code) && f.needs_consent !== 'SENSITIVE_RELIGION');
  const traitChoices = f => chips(`t-${f.code}`, f.options.map(o => [o.code, o.label]), mine.traits[f.code] ? [mine.traits[f.code]] : [], true);
  app.innerHTML = `<div class="narrow">${head('My traits', '내 특성', back(fromJoin))}
    ${couple ? '' : '<p class="muted">매칭하려면 흡연·음주와 그 밖의 특성 1개 이상을 골라 주세요.</p>'}
    <form id="traitsForm">${factors
      .map(
        f => `<section class="box"><h3>${esc(f.label)}${f.is_required ? ' <small>(필수)</small>' : ''}</h3><small>${
          f.is_public ? '추천 카드에 보여요' : '다른 사람에게 보이지 않아요'
        }</small>${
          f.needs_consent && !agreed.has(f.needs_consent)
            ? `<div data-factor="${esc(f.code)}"><p><small>${esc(f.label)} 정보는 따로 동의를 받아요. 동의를 거두면 바로 지워져요.</small></p><button type="button" data-consent="${esc(
                f.needs_consent,
              )}">동의하고 적기</button><p class="error" role="alert"></p></div>`
            : traitChoices(f)
        }</section>`,
      )
      .join('')}<p class="error"></p><button class="primary">저장</button></form></div>`;
  app.querySelectorAll('[data-consent]').forEach(b => {
    const slot = b.closest('[data-factor]');
    b.onclick = () => busy(b, async () => {
      await agree(b.dataset.consent);
      if (!app.isConnected) return;
      // 동의받은 항목만 바꿔서 편집 중인 다른 칩과 스크롤 위치를 유지한다.
      slot.innerHTML = traitChoices(factors.find(f => f.code === slot.dataset.factor));
      slot.querySelector('button')?.focus({ preventScroll: true });
    }, slot.querySelector('.error'));
  });
  app.querySelector('#traitsForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button.primary'), async () => {
      const traits = { ...mine.traits };
      for (const fac of factors) {
        const [v] = chosen(`t-${fac.code}`, f);
        if (v) {
          traits[fac.code] = v;
        } else delete traits[fac.code];
      }
      if (fromJoin && (!traits.SMOKING || !traits.DRINKING || Object.keys(traits).length < 3)) {
        throw new ApiError('FORM', '흡연·음주와 다른 특성 한 가지 이상을 선택해 주세요.', 422);
      }
      await api.put('/me/traits', { traits });
      if (!app.isConnected) return;
      toast('내 특성을 저장했어요.');
      returnFromEditor(fromJoin);
    }, f.querySelector(':scope > .error'));
  };
}

export async function idealPage(app, fromJoin = false) {
  const draftKey = `solossafy.draft.ideal.${memberKey()}`;
  app.innerHTML = loading();
  let factors;
  let mine;
  let s;
  let consents;
  try {
    [factors, mine, s, consents] = await Promise.all([
      api.get('/traits'),
      api.get('/me/preferences'),
      api.get('/me/match-settings'),
      api.get('/me/consents'),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  if (!app.isConnected) return;
  const saved = allPicks(factors, mine);
  const picks = { ...saved };
  const who = {
    want_genders: [...(s.want_genders ?? [])],
    age_min: s.age_min,
    age_max: s.age_max,
    match_campuses: [...(s.match_campuses ?? [])],
    exclude_same_class: s.exclude_same_class ?? true,
    paused: s.paused ?? false,
  };
  const whoSaved = JSON.stringify(who);
  const items = src => allRows(factors, src);
  let savedPicks = JSON.stringify(items(saved));
  // 희망 성별이 저장되면 서버가 이상형을 완료로 체크한다. 첫 탭만 작성한 동안은 이 탭에 임시 저장한다.
  let draft;
  try { draft = JSON.parse(sessionStorage.getItem(draftKey)); } catch { /* 현재 화면에서만 유지 */ }
  if (draft?.baseline !== whoSaved) draft = null;
  if (draft?.who) {
    for (const key of Object.keys(who)) who[key] = draft.who[key];
  }
  let idealTab = draft?.who && !draft.traits ? 'traits' : 'who';
  let confirmedTraits = mine.length > 0 || !!draft?.traits;
  const saveDraft = partial => {
    try {
      if (partial) sessionStorage.setItem(draftKey, JSON.stringify({ baseline: whoSaved, ...partial }));
      else sessionStorage.removeItem(draftKey);
    } catch { /* 현재 화면에서만 유지 */ }
  };
  // 특성 하나 고르기 (app/src/idealRules.ts): 5단계 / 원하는 값 하나 / 여러 개
  const agreed = agreedSet(consents);
  const pickHtml = f => {
    if (f.needs_consent && !agreed.has(f.needs_consent)) {
      return `<p><small>${esc(f.label)}은 따로 동의를 받아요. 동의를 거두면 바로 지워져요.</small></p><button type="button" data-consent="${esc(
        f.needs_consent,
      )}">동의하고 고르기</button>`;
    }
    const codes = f.options.map(o => o.code);
    const rule = ruleOf(f.code, codes);
    const value = picks[f.code] ?? null;
    if (rule.kind === 'level') {
      const cur = value ?? 'NEUTRAL';
      return `<div><span>이 특성이 있는 사람</span> <small>${esc(labelOf(LEVELS, cur))}</small>
        <div class="levels">${LEVELS.map(
          ([code, text]) =>
            `<button type="button" class="${code === 'EXCLUDE' ? 'exclude' : ''}" data-f="${esc(f.code)}" data-level="${code}" aria-pressed="${
              cur === code
            }" aria-label="${esc(`${f.label}: ${text}`)}">${text}</button>`,
        ).join('')}</div></div>`;
    }
    const many = rule.kind === 'many';
    const list = [...f.options.map(o => [o.code, o.label]), ...(many || rule.any ? [['', '상관없음']] : [])];
    const on = code => (many ? (code === '' ? !(value ?? []).length : (value ?? []).includes(code)) : (value ?? '') === code);
    return `<div class="chips">${list
      .map(
        ([code, label]) =>
          `<button type="button" data-f="${esc(f.code)}" data-pick="${esc(code)}" aria-pressed="${on(code)}">${esc(label)}</button>`,
      )
      .join('')}</div>${many ? '<p><small>여러 개 고를 수 있어요.</small></p>' : ''}`;
  };
  const render = () => {
    const excluded = excludedCount(picks);
    const hasWho = who.want_genders.length > 0;
    const hasTraits = confirmedTraits || items(picks).length > 0;
    app.innerHTML = `<div class="narrow ideal-editor">${head('Ideal type', '이상형', back(fromJoin))}
      <div class="tabs" role="tablist">${[
        ['who', '만나고 싶은 사람'],
        ['traits', '원하는 특성'],
      ]
        .map(([v, l]) => `<button type="button" role="tab" data-tab="${v}" class="${idealTab === v ? 'active' : ''}" aria-selected="${idealTab === v}">${l}${(v === 'who' ? hasWho : hasTraits) && v !== idealTab ? '<small>✓ 완료</small>' : ''}</button>`)
        .join('')}</div>
      ${
        idealTab === 'who'
          ? `<section class="box" id="who"><label>성별 <small>매칭 시 1개 이상</small></label>${chips('genders', GENDERS, who.want_genders)}
            <label>나이 <small>미입력 시 제한 없음</small></label><div class="fields"><label>최소<input name="min" type="number" min="19" max="60" value="${esc(
              who.age_min,
            )}"></label><label>최대<input name="max" type="number" min="19" max="60" value="${esc(who.age_max)}"></label></div>
            <label>캠퍼스 <small>미선택 시 전체</small></label>${chips('campuses', CAMPUSES, who.match_campuses)}
            <label class="check"><input type="checkbox" name="exclude" ${who.exclude_same_class ? 'checked' : ''}>같은 반 사람은 서로 안 보이게 하기</label>
            ${
              s.mode === 'MATCHING'
                ? `<label class="check"><input type="checkbox" name="paused" ${who.paused ? 'checked' : ''}>잠시 쉬기 (추천에서 빠지고 매칭은 유지돼요)</label>
                   <button type="button" id="leaveMatching">매칭 참여 끄기</button>`
                : ''
            }<p><small>이 조건은 다른 사람에게 보이지 않아요.</small></p></section>`
          : `<p class="muted">선택은 비공개예요. ‘제외’한 상대와는 서로 추천되지 않아요.</p>
            ${factors
              .map(f => `<section class="box"><h3>${esc(f.label)}</h3>${pickHtml(f)}</section>`)
              .join('')}`
      }
      ${excluded ? `<p class="muted">제외를 ${excluded}개 골랐어요. 많이 고르면 추천이 크게 줄어요.</p>` : ''}
      <p class="error"></p><button type="button" id="save" class="primary">저장</button></div>`;
    const readWho = () => {
      const box = app.querySelector('#who');
      if (!box) {
        return;
      }
      who.want_genders = chosen('genders', box);
      who.match_campuses = chosen('campuses', box);
      who.age_min = box.querySelector('[name=min]').value ? Number(box.querySelector('[name=min]').value) : null;
      who.age_max = box.querySelector('[name=max]').value ? Number(box.querySelector('[name=max]').value) : null;
      who.exclude_same_class = box.querySelector('[name=exclude]').checked;
      const paused = box.querySelector('[name=paused]');
      if (paused) {
        who.paused = paused.checked;
      }
    };
    app.querySelectorAll('[data-tab]').forEach(b => {
      b.onclick = () => {
        readWho();
        idealTab = b.dataset.tab;
        render();
        app.querySelector('[aria-selected="true"]').focus({ preventScroll: true });
      };
    });
    app.querySelectorAll('[data-level]').forEach(b => {
      b.onclick = () => {
        picks[b.dataset.f] = b.dataset.level;
        render();
      };
    });
    app.querySelectorAll('[data-consent]').forEach(b => {
      b.onclick = () =>
        busy(b, async () => {
          readWho();
          await agree(b.dataset.consent);
          agreed.add(b.dataset.consent);
          render();
        });
    });
    app.querySelectorAll('[data-pick]').forEach(b => {
      b.onclick = () => {
        const f = factors.find(x => x.code === b.dataset.f);
        const rule = ruleOf(f.code, f.options.map(o => o.code));
        const code = b.dataset.pick;
        if (rule.kind === 'many') {
          const cur = picks[f.code] ?? [];
          picks[f.code] = code === '' ? [] : cur.includes(code) ? cur.filter(c => c !== code) : [...cur, code];
        } else {
          picks[f.code] = code === '' || picks[f.code] === code ? null : code;
        }
        render();
      };
    });
    const leave = app.querySelector('#leaveMatching');
    if (leave) {
      leave.onclick = () =>
        confirmBox('추천에서 빠지고 새 추천도 받지 않아요. 나중에 다시 참여할 수 있어요.', '끄기', async () => {
          await api.post('/me/matching/leave');
          location.hash = 'me';
        });
    }
    const moveTo = tab => {
      idealTab = tab;
      render();
      window.scrollTo(0, 0);
      app.querySelector('[aria-selected="true"]').focus({ preventScroll: true });
    };
    app.querySelector('#save').onclick = e => {
      const invalid = app.querySelector('#who input:invalid');
      if (invalid) return invalid.reportValidity();
      readWho();
      const editor = app.querySelector('.ideal-editor');
      busy(e.currentTarget, async () => {
        const current = idealTab;
        const rows = items(picks);
        const whoReady = who.want_genders.length > 0;
        const traitsReady = current === 'traits' || confirmedTraits || rows.length > 0;
        if (current === 'who' && !whoReady) {
          throw new ApiError('FORM', '만나고 싶은 성별을 하나 이상 골라 주세요.', 422);
        }
        if (!traitsReady) {
          saveDraft({ who });
          moveTo('traits');
          toast('만나고 싶은 사람을 임시 저장했어요.');
          return;
        }
        editor.inert = true;
        try {
          // 원하는 특성은 모두 ‘상관없음’이어도 저장을 누른 경우 작성한 것으로 본다.
          if (JSON.stringify(rows) !== savedPicks) {
            await api.put('/me/preferences', { items: rows });
            savedPicks = JSON.stringify(rows);
          }
          if (!app.isConnected) return;
          confirmedTraits = true;
          if (!whoReady) {
            saveDraft({ traits: true });
            moveTo('who');
            toast('원하는 특성을 저장했어요.');
            return;
          }
          if (JSON.stringify(who) !== whoSaved) {
            saveDraft({ who, traits: true });
            await api.put('/me/match-settings', { mode: s.mode, ...who });
          }
          saveDraft(null);
          if (!app.isConnected) return;
          toast('이상형을 저장했어요.');
          returnFromEditor(fromJoin);
        } finally {
          editor.inert = false;
        }
      });
    };
  };
  render();
}

export async function top5Page(app) {
  app.innerHTML = loading();
  let saved;
  try {
    saved = (await api.get('/me/priorities')).factors;
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  let order = priorityOrder(saved);
  const render = () => {
    app.innerHTML = `<div class="narrow">${head('Priorities', '이상형 우선순위', back())}
      <p>위에 놓을수록 추천에 더 크게 반영돼요.</p>
      <p class="muted">나만 볼 수 있어요. 바꾼 순서는 조금 뒤 추천에 반영돼요.</p>
      ${order
        .map((code, i) => {
          const [, label, hint] = PRIORITY_FACTORS.find(([c]) => c === code) ?? [code, code, ''];
          return `<div class="box flex"><div style="flex:1"><h3>${i + 1}위 ${esc(label)}</h3><small>${esc(hint)}</small></div>${
            i ? `<button type="button" data-up="${i}" aria-label="${esc(label)} 위로">▲ 위로</button>` : ''
          }</div>`;
        })
        .join('')}
      <p class="error"></p><div class="flex"><button type="button" id="save" class="primary">이 순서로 저장</button>${
        saved.length ? '<button type="button" id="reset">순위 없애기</button>' : ''
      }</div></div>`;
    app.querySelectorAll('[data-up]').forEach(b => {
      b.onclick = () => {
        const i = Number(b.dataset.up);
        [order[i - 1], order[i]] = [order[i], order[i - 1]];
        render();
      };
    });
    const save = (factors, btn) =>
      busy(btn, async () => {
        await api.put('/me/priorities', { factors });
        toast('저장했어요.');
        location.hash = 'me';
      });
    app.querySelector('#save').onclick = e => save(order, e.currentTarget);
    const reset = app.querySelector('#reset');
    if (reset) {
      reset.onclick = e => save([], e.currentTarget);
    }
  };
  render();
}
