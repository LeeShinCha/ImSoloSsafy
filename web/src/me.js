// 내 프로필: 매칭 참여, 프로필(사진 포함) → 내 특성 → 이상형(만나고 싶은 사람 포함) → 이상형 우선순위 → 양보할 수 없는 가치관, 동의·로그아웃·탈퇴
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
import { journey } from './journey.js';
import { busy, chips, chosen, confirmBox, esc, failed, head, icon, loading, toast } from './ui.js';

const MY_CONSENTS = MATCHING_CONSENTS; // 구현점 1에서 쓰는 선택 동의 (동의 관리에 늘 보인다)
const withdrawnNow = new Set(); // 이 화면에서 방금 철회한 동의 → '다시 동의하기'
const REVIEW = {
  PENDING: '운영자 확인 중이에요. 승인되면 다른 사람에게 보여요.',
  APPROVED: '공개 중이에요.',
  REJECTED: '공개할 수 없는 사진이에요. 다른 사진을 올려 주세요.',
};
const agreedSet = list => new Set(list.filter(c => c.agreed).map(c => c.kind));
const agree = kind => api.post('/me/consents', { kind });
const back = () => ['#me', '내 프로필'];
const menuRow = (href, label, note = '') => `<a href="${href}">${label}<small>${note}</small>${icon('next')}</a>`;
const optional = request => request.catch(() => null); // 못 받아도 나머지 메뉴는 쓸 수 있다

export async function mePage(app, onSignedOut) {
  app.innerHTML = loading();
  let consents;
  let sanctions;
  let settings;
  let couple;
  let profile;
  let photos;
  try {
    [consents, sanctions, settings, couple, profile, photos] = await Promise.all([
      api.get('/me/consents'),
      api.get('/me/sanctions'),
      api.get('/me/match-settings'),
      journey().then(j => j.relation === 'COUPLE'),
      optional(api.get('/me/profile')),
      optional(api.get('/me/photos')),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const status = settings.mode !== 'MATCHING' ? '참여 안 함' : settings.paused ? '쉬는 중' : '참여 중';
  const face = photos?.find(p => p.is_primary) ?? photos?.[0];
  const agreedNow = new Set(consents.filter(c => c.agreed).map(c => c.kind));
  app.innerHTML = `<div class="narrow"><h1 class="sr-only">내 프로필</h1>
    <div class="me-top"><a class="me-face" href="#me/profile" aria-label="프로필 고치기">${
      face ? `<img src="${esc(face.thumb_url || face.url)}" alt="">` : icon('me')
    }</a>
      ${profile ? `<strong class="me-name">${esc(profile.name)}</strong><span class="muted">${esc(labelOf(CAMPUSES, profile.campus))} 캠퍼스</span>` : '<strong class="me-name">아직 프로필이 없어요</strong>'}
      <p class="${!couple && status === '참여 중' ? 'me-on' : ''}">${couple ? '커플로 이용 중이라 연애 추천에는 나오지 않아요.' : `매칭: ${status}`}</p>
      ${
        couple
          ? '<a class="btn" href="#feed/friends">친구 찾기</a>'
          : settings.mode !== 'MATCHING'
            ? '<a class="btn love" href="#join">매칭 참여하기</a>'
            : '<a class="btn" href="#me/profile">프로필 고치기</a>'
      }</div>
    ${sanctions
      .filter(s => s.active)
      .map(
        s => `<div class="box"><h3>이용 제한 중</h3><p>${esc(s.reason)}</p><small>${
          s.ends_at ? `${new Date(s.ends_at).toLocaleDateString('ko-KR')}까지` : '기간이 정해지지 않았어요'
        }</small></div>`,
      )
      .join('')}
    <nav class="box menu" aria-label="내 프로필 메뉴">
      ${menuRow('#me/profile', '프로필', '사진 포함')}${menuRow('#me/friends', '친구 프로필')}${menuRow('#me/traits', '내 특성')}
      ${couple ? '' : menuRow('#me/ideal', '이상형') + menuRow('#me/top5', '이상형 우선순위') + menuRow('#me/dealbreakers', '양보할 수 없는 가치관')}
      ${menuRow('#test', '내 성향 테스트', '유형 결과·가치관')}${menuRow('#start/relation', '현재 상태 다시 고르기', '솔로·커플·둘러보기')}
    </nav>
    <div class="box"><h3>동의 관리</h3><p><small>실수로 철회했으면 같은 자리의 ‘다시 동의하기’를 누르면 돼요.</small></p>${MY_CONSENTS.map(kind => {
      const name = esc(CONSENTS[kind] ?? kind);
      return agreedNow.has(kind)
        ? `<div class="consent-row"><span>${name} · 동의함</span><button type="button" data-withdraw="${esc(kind)}">동의 철회</button></div>`
        : `<div class="consent-row"><span>${name} · 동의 안 함</span><button type="button" class="primary" data-agree="${esc(kind)}">${
            withdrawnNow.has(kind) ? '다시 동의하기' : '동의하기'
          }</button></div>`;
    }).join('')}</div>
    <div class="flex"><button type="button" id="logout">로그아웃</button><button type="button" id="leave" class="quiet">탈퇴</button></div><p class="error"></p></div>`;
  app.querySelectorAll('[data-withdraw]').forEach(btn => {
    const kind = btn.dataset.withdraw;
    btn.onclick = () =>
      confirmBox(
        `${CONSENTS[kind] ?? kind} 동의를 거두면 이 동의로 쓰던 기능이 바로 멈춰요. ${CONSENT_WITHDRAW_NOTE[kind] ?? '관련 정보가 지워질 수 있어요.'}`,
        '철회하기',
        async () => {
          await api.del(`/me/consents/${kind}`);
          withdrawnNow.add(kind);
          toast('동의를 철회했어요. 같은 자리에서 다시 동의할 수 있어요.');
          mePage(app, onSignedOut);
        },
      );
  });
  app.querySelectorAll('[data-agree]').forEach(btn => {
    btn.onclick = () =>
      busy(btn, async () => {
        await agree(btn.dataset.agree);
        withdrawnNow.delete(btn.dataset.agree);
        toast('동의했어요.');
        mePage(app, onSignedOut);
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
  WANT_GENDERS: ['만나고 싶은 사람 정하기', '#me/ideal'],
  PROFILE: ['프로필 만들기', '#me/profile'],
  INTERESTS: ['취미 고르기', '#me/profile'],
  SECOND_PHOTO: ['승인된 사진이 두 장 필요해요', '#me/profile'],
  PRIMARY_PHOTO: ['사진 올리기', '#me/profile'],
  PHOTO_REVIEW: ['사진 확인', null, '운영자가 사진을 확인하고 있어요. 승인되면 참여할 수 있어요.'],
  LOVE_LANGUAGE: ['사랑의 언어 테스트', '#love-test/RECEIVE'],
};
const stepFor = code =>
  code.startsWith('TRAIT_') ? ['흡연·음주 알려 주기', '#me/traits'] : STEPS[code] ?? [code, null, '이 항목이 더 필요해요.'];

export async function joinPage(app) {
  if ((await journey()).relation === 'COUPLE') {
    app.innerHTML = `<div class="narrow">${head('매칭 참여', back())}<div class="box"><p>현재 상태가 커플이에요. 솔로나 둘러보기로 바꾸면 연애 추천에 참여할 수 있어요.</p><a class="btn primary" href="#start/relation">현재 상태 다시 고르기</a></div></div>`;
    return;
  }
  app.innerHTML = loading();
  let s;
  try {
    s = await api.get('/me/match-settings');
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const needsConsent = s.missing.includes('DATING_ADULT_CONSENT');
  const steps = [...new Map(s.missing.filter(m => m !== 'DATING_ADULT_CONSENT').map(m => [stepFor(m)[0], stepFor(m)])).values()];
  const ready = s.missing.length === 0;
  app.innerHTML = `<div class="narrow">${head('매칭 참여', back())}
    <p>참여하면 추천 카드에 실명, 나이, 사진과 공개한 프로필이 보여요. 언제든 끌 수 있어요.</p>
    ${
      needsConsent && !s.missing.includes('ADULT')
        ? `<div class="box"><p>성인이며, 내 프로필을 다른 참여자에게 보여 주고 추천받는 데 동의해요.</p><button type="button" id="consent" class="primary">동의하고 계속</button><p class="error"></p></div>`
        : ''
    }
    ${steps.length ? `<div class="box"><h3>남은 준비</h3><ul class="todo">${steps
      .map(([label, href, wait]) => `<li>${href ? `<a href="${href}">${esc(label)}</a>` : `<strong>${esc(label)}</strong> <small>${esc(wait)}</small>`}</li>`)
      .join('')}</ul></div>` : ''}
    ${s.mode === 'MATCHING' ? '<div class="box"><h3>이미 매칭에 참여하고 있어요.</h3><a class="btn primary" href="#feed">추천 보러 가기</a></div>' : ''}
    ${ready && s.mode !== 'MATCHING' ? '<h3>준비가 끝났어요.</h3>' : ''}
    ${s.mode === 'MATCHING' ? '' : `<button type="button" id="start" class="primary" ${ready ? '' : 'disabled'}>참여 시작</button><p class="error"></p>`}</div>`;
  const consent = app.querySelector('#consent');
  if (consent) {
    consent.onclick = () =>
      busy(consent, async () => {
        await agree('DATING_ADULT');
        joinPage(app);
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
      location.hash = 'feed';
    });
}

async function photoSection(root) {
  const box = root.querySelector('#photos');
  const [photos, consents] = await Promise.all([api.get('/me/photos'), api.get('/me/consents')]);
  const agreed = agreedSet(consents).has('PHOTO_PROCESSING');
  box.innerHTML = `<h3>사진</h3><small>사진은 2~6장 등록해 주세요. 추천에는 대표 사진만, 매칭 후에는 승인된 사진 전체가 보여요. 사진 속 위치 정보는 자동으로 지워요. 사진은 고르는 즉시 저장돼요.</small>
    ${agreed ? '' : '<p>사진은 운영자가 확인한 뒤 공개돼요. 사진을 저장하고 확인하는 데 동의해 주세요.</p><button type="button" id="photoConsent" class="primary">동의하고 계속</button>'}
    <div class="photo-grid">${photos
      .map(
        p => `<figure><img src="${esc(p.thumb_url || p.url)}" alt="내 사진"><figcaption><strong>${p.is_primary ? '대표 사진' : '추가 사진'}</strong><br>
        <small>${esc(REVIEW[p.review_status] ?? p.review_status)}</small><div class="flex">${
          p.is_primary ? '' : `<button type="button" data-primary="${p.id}">대표로</button>`
        }<button type="button" data-del="${p.id}">삭제</button></div></figcaption></figure>`,
      )
      .join('')}</div>${photos.length ? '' : '<p>아직 올린 사진이 없어요.</p>'}
    ${agreed ? '<label class="btn wide">사진 고르기<input type="file" id="file" accept="image/jpeg,image/png,image/webp" hidden></label>' : ''}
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
  let consents;
  try {
    [profile, interests, consents] = await Promise.all([
      api.get('/me/profile').catch(e => {
        if (e instanceof ApiError && e.code === 'PROFILE_NOT_FOUND') {
          return null;
        }
        throw e;
      }),
      api.get('/interests'),
      api.get('/me/consents'),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const p = profile ?? {};
  const religionOk = agreedSet(consents).has('SENSITIVE_RELIGION');
  app.innerHTML = `<div class="narrow">${head('프로필', back())}
    ${profile ? `<p>${esc(profile.name)} · ${esc(labelOf(CAMPUSES, profile.campus))}</p>` : ''}
    <section class="box" id="photos">${loading()}</section>
    <form class="box" id="profileForm">
      <label>한 줄 소개 <small>(300자 · 연락처는 쓸 수 없어요)</small><textarea name="bio" maxlength="300">${esc(p.bio)}</textarea></label>
      <label>취미 <small>같은 취미가 있으면 추천 이유에 보여요. 매칭에 참여하려면 하나 이상 골라 주세요.</small></label>
      ${chips('interests', interests.map(i => [i.id, i.name]), p.interest_ids ?? [])}
      <label>좋아하는 데이트</label>${chips('dates', DATE_STYLES, p.date_styles ?? [])}
      <div class="fields">
        <label>해시태그 <small>띄어쓰기로 나눠 5개까지</small><input name="tags" value="${esc((p.hashtags ?? []).join(' '))}"></label>
        <label>MBTI (선택)<input name="mbti" maxlength="4" value="${esc(p.mbti)}"></label>
        <label>키 (선택, cm)<input name="height" type="number" min="100" max="250" value="${esc(p.height_cm)}"></label>
        <label>SNS 아이디 (선택)<input name="sns" maxlength="60" value="${esc(p.sns_handle)}"></label>
      </div>
      <label>SNS를 보여 줄 사람 <small>둘 다 고를 수 있어요. 아무것도 안 고르면 아무에게도 보이지 않아요.</small></label>${chips(
        'snsv',
        SNS_AUDIENCES,
        snsAudiences(p.sns_visibility),
      )}
      <label>종교 (선택)</label>${
        religionOk
          ? chips('religion', RELIGIONS, p.religion ? [p.religion] : [], true)
          : '<p><small>종교는 민감정보라서 따로 동의를 받아요. 적으면 추천 카드에 보이고, 동의를 거두면 바로 지워져요.</small></p><button type="button" id="religionConsent">동의하고 종교 적기</button>'
      }
      <label class="check"><input type="checkbox" name="hide" ${p.hide_campus ? 'checked' : ''}>추천 카드에서 내 캠퍼스 숨기기</label>
      <small>이름과 나이는 카드에 보이고, 반과 이메일은 보이지 않아요.</small>
      <div class="save-bar"><p class="error"></p><button class="primary wide">저장</button></div></form></div>`;
  photoSection(app).catch(e => {
    app.querySelector('#photos').innerHTML = failed(e);
  });
  const rc = app.querySelector('#religionConsent');
  if (rc) {
    rc.onclick = () => busy(rc, async () => (await agree('SENSITIVE_RELIGION'), profilePage(app)));
  }
  app.querySelector('#profileForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button.primary'), async () => {
      await api.put('/me/profile', {
        bio: f.bio.value.trim() || null,
        hide_campus: f.hide.checked,
        interest_ids: chosen('interests', f).map(Number),
        mbti: f.mbti.value.trim().toUpperCase() || null,
        religion: religionOk ? chosen('religion', f)[0] ?? null : null,
        height_cm: f.height.value ? Number(f.height.value) : null,
        sns_handle: f.sns.value.trim() || null,
        sns_visibility: snsVisibility(chosen('snsv', f)),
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

export async function traitsPage(app) {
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
  app.innerHTML = `<div class="narrow">${head('내 특성', back())}
    <p class="muted">서로의 이상형에 맞는지 계산할 때 써요. 비워 둔 항목은 계산에서 빠져요.</p>
    <form id="traitsForm">${factors
      .map(
        f => `<section class="box"><h3>${esc(f.label)}${f.is_required ? ' <small>(필수)</small>' : ''}</h3><small>${
          f.is_public ? '추천 카드에 보여요' : '다른 사람에게 보이지 않아요'
        }</small>${
          f.needs_consent && !agreed.has(f.needs_consent)
            ? `<p><small>${esc(f.label)} 정보는 따로 동의를 받아요. 동의를 거두면 바로 지워져요.</small></p><button type="button" data-consent="${esc(
                f.needs_consent,
              )}">동의하고 적기</button>`
            : chips(`t-${f.code}`, f.options.map(o => [o.code, o.label]), mine.traits[f.code] ? [mine.traits[f.code]] : [], true)
        }</section>`,
      )
      .join('')}<div class="save-bar"><p class="error"></p><button class="primary wide">저장</button></div></form></div>`;
  app.querySelectorAll('[data-consent]').forEach(b => {
    b.onclick = () => busy(b, async () => (await agree(b.dataset.consent), traitsPage(app)));
  });
  app.querySelector('#traitsForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button.primary'), async () => {
      const traits = {};
      for (const fac of factors) {
        const [v] = chosen(`t-${fac.code}`, f);
        if (v) {
          traits[fac.code] = v;
        }
      }
      await api.put('/me/traits', { traits });
      toast('내 특성을 저장했어요.');
      location.hash = 'me';
    });
  };
}

let idealTab = 'who';
export async function idealPage(app, tab) {
  if (tab) {
    idealTab = tab;
  }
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
    app.innerHTML = `<div class="narrow">${head('이상형', back())}
      <div class="tabs" role="tablist">${[
        ['who', '만나고 싶은 사람'],
        ['traits', '원하는 특성'],
      ]
        .map(([v, l]) => `<button type="button" role="tab" data-tab="${v}" class="${idealTab === v ? 'active' : ''}" aria-selected="${idealTab === v}">${l}</button>`)
        .join('')}</div>
      ${
        idealTab === 'who'
          ? `<section class="box" id="who"><label>성별 <small>매칭에 참여하려면 하나 이상 골라 주세요.</small></label>${chips('genders', GENDERS, who.want_genders)}
            <label>나이 <small>비워 두면 상관없음이에요.</small></label><div class="fields"><label>최소<input name="min" type="number" min="19" max="99" value="${esc(
              who.age_min,
            )}"></label><label>최대<input name="max" type="number" min="19" max="99" value="${esc(who.age_max)}"></label></div>
            <label>캠퍼스 <small>고르지 않으면 모든 캠퍼스에서 추천해요.</small></label>${chips('campuses', CAMPUSES, who.match_campuses)}
            <label class="check"><input type="checkbox" name="exclude" ${who.exclude_same_class ? 'checked' : ''}>같은 반 사람은 서로 안 보이게 하기</label>
            ${
              s.mode === 'MATCHING'
                ? `<label class="check"><input type="checkbox" name="paused" ${who.paused ? 'checked' : ''}>잠시 쉬기 (추천에서 빠지고 매칭은 유지돼요)</label>
                   <button type="button" id="leaveMatching">매칭 참여 끄기</button>`
                : ''
            }<p><small>이 조건은 다른 사람에게 보이지 않아요.</small></p></section>`
          : `<p class="muted">특성마다 하나씩 골라 주세요. 나만 볼 수 있어요. ‘제외’를 고르면 그 사람과 나는 서로 추천에 나오지 않아요. 상대가 적지 않은 항목은 계산하지 않아요.</p>
            ${factors
              .map(f => `<section class="box"><h3>${esc(f.label)}</h3>${pickHtml(f)}</section>`)
              .join('')}`
      }
      ${excluded ? `<p class="muted">제외를 ${excluded}개 골랐어요. 많이 고르면 추천이 크게 줄어요.</p>` : ''}
      <div class="save-bar"><p class="error"></p><small>두 탭 모두 저장 버튼 하나로 함께 저장돼요.</small><button type="button" id="save" class="primary">저장</button></div></div>`;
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
    app.querySelector('#save').onclick = e => {
      readWho();
      busy(e.currentTarget, async () => {
        if (JSON.stringify(who) !== whoSaved) {
          if (s.mode === 'MATCHING' && who.want_genders.length === 0) {
            idealTab = 'who';
            render();
            throw new ApiError('VALIDATION_ERROR', '만나고 싶은 성별을 하나 이상 골라 주세요.', 422);
          }
          await api.put('/me/match-settings', { mode: s.mode, ...who });
        }
        if (JSON.stringify(items(picks)) !== JSON.stringify(items(saved))) {
          await api.put('/me/preferences', { items: items(picks) });
        }
        toast('이상형을 저장했어요.');
        location.hash = 'me';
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
    app.innerHTML = `<div class="narrow">${head('이상형 우선순위', back())}
      <p>중요하게 보는 순서대로 놓아 주세요. 위에 있을수록 추천에 더 크게 반영돼요 (1위부터 2.0·1.75·1.5·1.25배).</p>
      <p class="muted">나만 볼 수 있어요. 바꾼 순서는 조금 뒤 추천에 반영돼요.</p>
      <ol class="rank">${order
        .map((code, i) => {
          const [, label, hint] = PRIORITY_FACTORS.find(([c]) => c === code) ?? [code, code, ''];
          return `<li class="row"><b>${i + 1}위</b><span><strong>${esc(label)}</strong><small>${esc(hint)}</small></span>${
            i ? `<button type="button" data-up="${i}" aria-label="${esc(label)} 위로" title="위로">${icon('up')}</button>` : ''
          }</li>`;
        })
        .join('')}</ol>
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

export async function dealbreakersPage(app) {
  app.innerHTML = loading();
  let questions;
  let mine;
  let answers;
  try {
    [questions, mine, answers] = await Promise.all([
      api.get('/assessments/values/questions'),
      api.get('/me/dealbreakers'),
      api.get('/assessments/values/me'),
    ]);
  } catch (e) {
    app.innerHTML = failed(e);
    return;
  }
  const answered = new Map(answers.answers.map(a => [a.question_id, a.is_ok]));
  const list = questions.filter(q => answered.has(q.id));
  if (!list.length) {
    toast('가치관 테스트를 먼저 해 주세요.');
    location.replace('#values'); // 답한 문항 중에서 고르므로 테스트부터 한다
    return;
  }
  const max = mine.max_count ?? 5;
  const ids = new Set(mine.question_ids.filter(id => answered.has(id)));
  const render = () => {
    app.innerHTML = `<div class="narrow">${head('양보할 수 없는 가치관', back())}
      <p>여기서 고른 문항 중, 나와 다른 답을 가지고 있는 사람과는 서로 추천되지 않아요.</p>
      <p class="muted">내가 답한 문항만 ${max}개까지 고를 수 있어요. 고르지 않아도 되고, 다른 사람에게는 보이지 않아요.</p>${
        list.length < questions.length ? `<p><a class="text-link" href="#values">아직 답하지 않은 가치관 ${questions.length - list.length}문항 답하기</a></p>` : ''
      }
      <div class="box">${list
              .map(
                q => `<label class="check"><input type="checkbox" data-q="${q.id}" ${ids.has(q.id) ? 'checked' : ''}><span>${esc(q.body)}<small>내 답: ${
                  answered.get(q.id) ? '괜찮다' : '안 괜찮다'
                }</small></span></label>`,
              )
              .join('')}</div>
      <div class="save-bar"><p class="error"></p><button type="button" id="save" class="primary wide" ${ids.size > max ? 'disabled' : ''}>저장 (${ids.size}/${max})</button></div></div>`;
    app.querySelectorAll('[data-q]').forEach(c => {
      c.onchange = () => {
        const id = Number(c.dataset.q);
        if (c.checked) {
          ids.add(id);
        } else {
          ids.delete(id);
        }
        render();
      };
    });
    app.querySelector('#save').onclick = e =>
      busy(e.currentTarget, async () => {
        await api.put('/me/dealbreakers', { question_ids: [...ids] });
        toast('저장했어요.');
        location.hash = 'me';
      });
  };
  render();
}
