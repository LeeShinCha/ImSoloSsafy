import { GENDERS } from '../../app/src/labels.ts';
import { ApiError, api } from './api.js';
import { backLabel, bookRecord, nextLabel, palace, petalProgress } from './application.js';
import { journey } from './journey.js';
import { photoSection } from './me.js';
import { busy, chips, chosen, confirmBox, esc, failed, loading, toast } from './ui.js';

const STEPS = ['who', 'profile', 'photos', 'traits', 'interests', 'finish'];
const PHOTO_CODES = ['PRIMARY_PHOTO', 'SECOND_PHOTO', 'PHOTO_REVIEW'];
const LATER_NOTICE = '저장한 내용은 남아 있어요. 매칭에 참여하려면 마이페이지에서 준비를 이어서 마쳐야 해요.';

export function remindOnJoinExit(app) {
  if (app.querySelector('.join-form[data-incomplete]') && !/^#(?:join(?:\/|$)|start\/relation$|love-test\/RECEIVE$)/.test(location.hash)) {
    toast('매칭에 참여하려면 마이페이지에서 남은 준비를 이어서 마쳐 주세요.');
  }
}

const stepFor = code => {
  if (PHOTO_CODES.includes(code)) return 'photos';
  if (code.startsWith('TRAIT_')) return 'traits';
  return { WANT_GENDERS: 'who', PROFILE: 'profile', INTERESTS: 'interests' }[code] ?? 'finish';
};

// 입주 신청서와 같은 책에 이어서 쓴다. 왼쪽에는 무엇까지 마쳤는지 보인다.
const RECORD = [['만나고 싶은 사람', 'who'], ['한 줄 소개', 'profile'], ['프로필 사진', 'photos'], ['생활 습관', 'traits'], ['취미', 'interests']];
const setupFrame = (content, settings) => {
  const left = new Set(settings.missing.map(stepFor));
  const waiting = settings.missing.includes('PHOTO_REVIEW') ? 'photos' : ''; // 올린 사진을 운영자가 확인하는 중
  const rows = RECORD.map(([label, step]) => [label, step === waiting ? '확인 중' : left.has(step) ? '' : '완료']);
  return `<section class="match-setup" aria-label="매칭 준비">${palace}<div class="book">${bookRecord('입주 기록', '매칭 준비', rows)}<div class="paper">${content}</div></div></section>`;
};

const go = step => { location.hash = `join/${step}`; };
const requireChoice = (value, message) => {
  if (!value) throw new ApiError('VALIDATION_ERROR', message, 422);
};
const profileRequest = () => api.get('/me/profile').catch(e => {
  if (e.code === 'PROFILE_NOT_FOUND') return null;
  throw e;
});

async function saveProfile(updates) {
  const p = (await profileRequest()) ?? {};
  await api.put('/me/profile', {
    bio: p.bio ?? null,
    hide_campus: p.hide_campus ?? false,
    interest_ids: p.interest_ids ?? [],
    mbti: p.mbti ?? null,
    religion: p.religion ?? null,
    height_cm: p.height_cm ?? null,
    sns_handle: p.sns_handle ?? null,
    sns_visibility: p.sns_visibility ?? 'MATCHED_ONLY',
    date_styles: p.date_styles ?? [],
    hashtags: p.hashtags ?? [],
    ...updates,
  });
}

const matchInput = s => ({
  mode: s.mode,
  paused: s.paused,
  want_genders: s.want_genders,
  age_min: s.age_min,
  age_max: s.age_max,
  match_campuses: s.match_campuses,
  exclude_same_class: s.exclude_same_class,
});

const submittedPhotos = photos => {
  const reviewable = photos.filter(p => ['APPROVED', 'PENDING'].includes(p.review_status));
  return reviewable.length >= 2 && reviewable.some(p => p.is_primary);
};

async function stepContent(step, settings) {
  if (step === 'who') {
    return {
      title: '어떤 사람을 만나고 싶어요?',
      note: '추천받고 싶은 성별을 골라 주세요. 여러 개 고를 수 있어요.',
      html: chips('join-genders', GENDERS, settings.want_genders),
      async save(form) {
        const want = chosen('join-genders', form);
        requireChoice(want.length, '추천받고 싶은 성별을 하나 이상 골라 주세요.');
        const current = await api.get('/me/match-settings');
        if (want.length !== current.want_genders.length || want.some(g => !current.want_genders.includes(g))) {
          await api.put('/me/match-settings', { ...matchInput(current), want_genders: want });
        }
      },
    };
  }
  if (step === 'profile') {
    const p = await profileRequest();
    return {
      title: '나를 한 줄로 소개해 볼까요?',
      note: '어떻게 시간을 보내는지, 무엇을 좋아하는지 편하게 적어 보세요. 소개는 비워도 돼요.',
      html: `<label>한 줄 소개<textarea name="bio" rows="4" maxlength="300" placeholder="예: 주말엔 동네 카페를 찾아다녀요.">${esc(p?.bio)}</textarea></label>
        <small>연락처는 적을 수 없어요. 마이페이지에서 프로필을 언제든 수정할 수 있어요.</small>`,
      async save(form) {
        await saveProfile({ bio: form.elements.bio.value.trim() || null });
      },
    };
  }
  if (step === 'photos') {
    return {
      title: '프로필 사진을 골라 주세요',
      note: '대표 사진을 포함해 두 장이 필요해요. 사진 확인을 기다리는 동안 다음 단계도 할 수 있어요.',
      html: `<section id="joinPhotos" class="join-photos">${loading()}</section>`,
      async save() {
        requireChoice(submittedPhotos(await api.get('/me/photos')), '대표 사진을 포함해 사진 두 장을 올려 주세요.');
      },
    };
  }
  if (step === 'traits') {
    const [catalog, mine] = await Promise.all([api.get('/traits'), api.get('/me/traits')]);
    const required = catalog.filter(f => f.is_required);
    return {
      title: '평소 생활 습관을 알려 주세요',
      note: '서로에게 잘 맞는 사람을 추천할 때 참고해요.',
      html: required.map(f => `<fieldset><legend>${esc(f.label)}</legend>${chips(`join-${f.code}`, f.options.map(o => [o.code, o.label]), mine.traits[f.code] ? [mine.traits[f.code]] : [], true)}</fieldset>`).join(''),
      async save(form) {
        const current = await api.get('/me/traits');
        const traits = { ...current.traits };
        for (const f of required) {
          const [picked] = chosen(`join-${f.code}`, form);
          requireChoice(picked, `${f.label} 항목을 골라 주세요.`);
          traits[f.code] = picked;
        }
        await api.put('/me/traits', { traits });
      },
    };
  }
  const [catalog, profile] = await Promise.all([api.get('/interests'), profileRequest()]);
  return {
    title: '좋아하는 걸 하나 이상 골라 주세요',
    note: '공통 취미는 추천 카드에 추천 이유로 보여요.',
    html: chips('join-interests', catalog.map(i => [i.id, i.name]), profile?.interest_ids ?? []),
    async save(form) {
      const interest_ids = chosen('join-interests', form).map(Number);
      requireChoice(interest_ids.length, '취미를 하나 이상 골라 주세요.');
      await saveProfile({ interest_ids });
    },
  };
}

function showGate(app, settings, title, note, href, label) {
  app.innerHTML = setupFrame(`<div class="paper-heading"><h1>${title}</h1><p>${note}</p></div><div class="paper-actions"><a class="btn primary" href="${href}">${label}</a></div>`, settings);
}

async function nextMissing(settings) {
  const steps = new Set(settings.missing.map(stepFor));
  if (steps.has('photos') && submittedPhotos(await api.get('/me/photos'))) steps.delete('photos');
  return STEPS.find(step => steps.has(step)) ?? 'finish';
}

export async function joinPage(app, requested) {
  const [relationship, settings] = await Promise.all([journey(), api.get('/me/match-settings')]);
  if (!app.isConnected) return;
  if (relationship.relation === 'COUPLE') {
    return showGate(app, settings, '매칭 준비', '커플로 이용 중이에요. 연애 추천에 참여하려면 현재 상태를 먼저 바꿔 주세요.', '#start/relation', '현재 상태 다시 고르기');
  }
  if (settings.missing.includes('ADULT')) {
    return showGate(app, settings, '매칭 준비', '연애 매칭은 연 나이 19세부터 참여할 수 있어요. 광장에서 테스트와 이야기를 둘러볼 수 있어요.', '#home', '광장으로');
  }
  if (settings.mode === 'MATCHING' && !settings.missing.length && !requested) {
    return showGate(app, settings, '이미 매칭에 참여하고 있어요', '마이페이지에서 소개와 사진을 언제든 바꿀 수 있어요.', '#me/profile', '매칭 프로필 편집');
  }

  const step = STEPS.includes(requested) ? requested : await nextMissing(settings);
  const index = STEPS.indexOf(step);
  const done = step === 'finish';
  const missing = settings.missing.filter(code => code !== 'DATING_ADULT_CONSENT');
  const pending = missing.some(code => PHOTO_CODES.includes(code));
  const consentNeeded = settings.missing.includes('DATING_ADULT_CONSENT');
  const content = done
    ? {
        title: missing.length ? '마지막으로 한 번 더 확인해요' : '준비가 끝났어요',
        note: pending
          ? '대표 사진을 포함해 두 장이 승인되면 참여할 수 있어요. 저장한 내용은 그대로 남아요.'
          : missing.length
            ? '아직 저장할 내용이 있어요. 이어서 준비해 볼까요?'
            : '참여하면 추천 카드에 이름, 나이, 승인된 대표 사진과 공개 프로필이 보여요. 마이페이지에서 언제든 참여를 끌 수 있어요.',
        html: !missing.length && consentNeeded
          ? '<label class="check"><input type="checkbox" name="consent" required> 성인이며 내 프로필을 다른 참여자에게 보여 주고 추천받는 데 동의해요.</label>'
          : '',
      }
    : await stepContent(step, settings);
  if (!app.isConnected) return;

  app.innerHTML = setupFrame(`
    ${petalProgress('매칭 준비', index + 1, STEPS.length)}
    <div class="paper-heading"><h1 tabindex="-1">${content.title}</h1><p>${content.note}</p></div>
    <form class="join-form" data-incomplete>
      ${content.html}
      <p class="error" role="status"></p>
      <div class="paper-actions">
        <a class="btn" href="${index ? `#join/${STEPS[index - 1]}` : '#start/relation'}">${backLabel('이전')}</a>
        <button class="primary" type="submit">${nextLabel(!done ? '저장하고 다음' : missing.length ? '준비 이어하기' : settings.mode === 'MATCHING' ? '추천 보러 가기' : '매칭 참여 시작')}</button>
      </div>
      <button class="join-later" type="button">나중에 이어하기</button>
      <p class="join-reminder">저장한 내용은 마이페이지에서 이어서 할 수 있어요.</p>
    </form>`, settings);
  app.querySelector('h1').focus({ preventScroll: true });
  const form = app.querySelector('form');
  form.querySelector('.join-later').onclick = () => {
    confirmBox(LATER_NOTICE, '광장으로 가기', () => {
      delete form.dataset.incomplete;
      location.hash = 'home';
    });
  };
  form.onsubmit = event => {
    event.preventDefault();
    busy(form.querySelector('[type="submit"]'), async () => {
      if (!done) {
        await content.save(form);
        if (form.isConnected) go(STEPS[index + 1]);
        return;
      }
      const current = await api.get('/me/match-settings');
      if (!form.isConnected) return;
      if (current.missing.includes('LOVE_LANGUAGE')) { location.hash = 'love-test/RECEIVE'; return; }
      const required = current.missing.filter(code => code !== 'DATING_ADULT_CONSENT');
      if (required.length) {
        const next = await nextMissing(current);
        if (!form.isConnected) return;
        if (required.includes('ADULT') || next === 'finish') {
          toast('아직 참여 조건을 확인하고 있어요. 준비를 마치면 다시 시도해 주세요.');
          joinPage(app, 'finish').catch(error => { app.innerHTML = failed(error); });
        } else go(next);
        return;
      }
      if (current.missing.includes('DATING_ADULT_CONSENT')) {
        // 조건이 바뀌었으면 다시 보여 준 뒤 명시적으로 동의받는다.
        if (!form.elements.consent?.checked) {
          joinPage(app, 'finish').catch(error => { app.innerHTML = failed(error); });
          return;
        }
        await api.post('/me/consents', { kind: 'DATING_ADULT' });
      }
      if (current.mode !== 'MATCHING') {
        await api.put('/me/match-settings', { ...matchInput(current), mode: 'MATCHING', paused: false });
      }
      if (form.isConnected) {
        delete form.dataset.incomplete;
        location.hash = 'feed';
      }
    }, form.querySelector('.error'));
  };
  if (step === 'photos') {
    const photos = app.querySelector('#joinPhotos');
    photoSection(photos).catch(error => { photos.innerHTML = failed(error); });
  }
}
