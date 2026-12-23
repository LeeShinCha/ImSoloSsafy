// 로그인·가입 (설계 2.1). 로그인 전에 20문답을 풀고 오면(waiting) 결과를 보려면 가입하라고 알린다.
// 이메일 → 메일로 받은 인증 코드 → 처음이면 기본 정보와 필수 동의 3개. 체험 서버에서는 가상 회원으로 바로 들어갈 수 있다.
import { api, ApiError, tokens } from './api.js';
import { CAMPUSES, GENDERS } from '../../app/src/labels.ts';
import { privacyHtml } from './privacy.js';
import { $, busy, chips, chosen, esc, modal } from './ui.js';

const lead = waiting =>
  waiting
    ? `${LETTER}<div class="eyebrow">유형 테스트 20문항 완료</div><h1>결과를 확인하려면 가입해 주세요</h1>
    <p>가입을 마치면 나의 연애 캐릭터와 사랑의 언어 결과를 바로 보여 드려요. 이미 회원이면 같은 이메일로 들어오면 돼요.</p>`
    : '<div class="eyebrow">인연의 광장</div><h1>나는 쏠로싸피</h1>';

export async function loginPage(app, done, { waiting = false, onTest } = {}) {
  let demo = [];
  try {
    const r = await fetch('/demo/members');
    demo = r.ok ? await r.json() : [];
  } catch {
    demo = [];
  }
  if (!app.isConnected) return; // 기다리는 사이 화면이 바뀌었으면 떼어 낸 화면에 그리지 않는다
  const finish = pair => {
    tokens.set(pair);
    done();
  };
  app.innerHTML = `<div class="login${waiting ? ' has-result' : ''}">${lead(waiting)}${formHtml}
    <p class="entry-test">${
      waiting
        ? '답은 이 탭에 그대로 있어요. <a href="#home">답 다시 보기</a><button type="button" id="entryTest">처음부터 답하기</button>'
        : '처음 오셨나요? <button type="button" id="entryTest">20문답부터 해 보기</button>'
    }</p>
    ${
      demo.length
        ? `<details><summary>체험용 가상 회원으로 들어가기</summary><div class="demo-bar">${demo
            .map(m => `<button type="button" data-who="${esc(m.who)}">${esc(m.label)}</button>`)
            .join('')}</div><small>체험 서버에서만 보이는 버튼이에요.</small><p class="error"></p></details>`
        : ''
    }</div>`;
  app.querySelectorAll('[data-who]').forEach(btn => {
    btn.onclick = () =>
      busy(btn, async () => {
        const r = await fetch(`/demo/session?who=${encodeURIComponent(btn.dataset.who)}`, { method: 'POST' });
        if (!r.ok) throw new ApiError('HTTP_ERROR', '체험 로그인에 실패했어요.', r.status);
        finish(await r.json());
      }, btn.closest('details').querySelector('.error'));
  });

  $('#entryTest', app).onclick = onTest;
  const f = $('#signupForm', app);
  let step = 1;
  const show = n => {
    step = n;
    f.querySelectorAll('[data-step]').forEach(el => {
      const on = Number(el.dataset.step) === n;
      el.hidden = !on;
      el.querySelectorAll('input').forEach(i => {
        i.disabled = !on; // 안 보이는 칸의 필수 표시가 제출을 막지 않게
      });
    });
    $('#back', f).hidden = n === 1;
    $('#go', f).textContent = ['인증 코드 받기', '확인', '가입하기'][n - 1];
    f.querySelector('.error').textContent = '';
    f.querySelector(`[data-step="${n}"] input`).focus();
  };
  show(1);
  $('#back', f).onclick = () => show(1);
  $('#showPrivacy', f).onclick = e => {
    e.preventDefault(); // 체크박스가 같이 눌리지 않게
    modal(privacyHtml());
  };
  f.onsubmit = e => {
    e.preventDefault();
    busy($('#go'), async () => {
      const email = f.email.value.trim();
      if (step === 1) {
        await api.post('/auth/otp', { email }, { auth: false });
        $('#demoCode').textContent = demo.length ? await demoCode(email) : '';
        show(2);
        return;
      }
      const code = f.code.value.trim();
      if (step === 2) {
        try {
          finish(await api.post('/auth/verify', { email, code }, { auth: false }));
        } catch (err) {
          if (err instanceof ApiError && err.code === 'SIGNUP_REQUIRED') show(3);
          else throw err;
        }
        return;
      }
      const [campus] = chosen('campus', f);
      const [gender] = chosen('gender', f);
      if (!campus || !gender) throw new ApiError('FORM', '캠퍼스와 성별을 골라 주세요.', 422);
      if (!(f.terms.checked && f.privacy.checked && f.community.checked)) throw new ApiError('FORM', '필수 동의 3개에 모두 체크해 주세요.', 422);
      const signup = {
        real_name: f.real_name.value.trim(),
        campus,
        class_group: f.class_group.value.trim(),
        generation: Number(f.generation.value),
        gender,
        birth_year: Number(f.birth_year.value),
        terms_agreed: true,
        privacy_agreed: true,
        community_policy_agreed: true,
      };
      finish(await api.post('/auth/verify', { email, code, signup }, { auth: false }));
    });
  };
}

/** 체험 서버는 메일을 보내지 않으므로 코드를 화면에 알려 준다. 실제 서버에는 이 주소가 없다. */
async function demoCode(email) {
  const r = await fetch('/demo/code', { method: 'POST', body: JSON.stringify({ email }) });
  return r.ok ? `체험 서버라 메일은 가지 않아요. 인증 코드는 ${(await r.json()).code}이에요.` : '';
}

// 봉인된 결과 편지. 봉투가 살짝 들썩이고 봉랍이 빛난다.
const LETTER = `<svg class="sealed-letter" viewBox="0 0 150 96" aria-hidden="true"><path class="letter-paper" d="M29 12h92v60H29z"/><path class="letter-lines" d="M42 26h66M42 36h50"/>
  <rect class="letter-body" x="18" y="30" width="114" height="60" rx="6"/><path class="letter-fold" d="M20 34l55 34 55-34M20 88l40-31M130 88L90 57"/>
  <circle class="letter-seal" cx="75" cy="66" r="13"/><path class="letter-heart" d="M75 73c-10-7-7-13-3-13 2 0 3 2 3 3 0-1 1-3 3-3 4 0 7 6-3 13z"/></svg>`;

const formHtml = `<form id="signupForm">
  <p class="muted">SSAFY 교육생만 입장할 수 있어요.</p>
  <div data-step="1"><label>이메일<input name="email" type="email" required autocomplete="email"></label></div>
  <div data-step="2" hidden>
    <p>메일로 6자리 코드를 보냈어요. 5분 안에 입력해 주세요.</p><p class="muted" id="demoCode"></p>
    <label>인증 코드<input name="code" inputmode="numeric" maxlength="6" minlength="6" required autocomplete="one-time-code"></label>
  </div>
  <div data-step="3" hidden>
    <p class="muted">테스트와 추천에 쓰는 기본 정보예요. 반은 다른 사람에게 보이지 않아요.</p>
    <div class="fields">
      <label>이름(실명)<input name="real_name" maxlength="50" required></label>
      <label>기수<input name="generation" type="number" min="1" max="99" required></label>
      <label>반<input name="class_group" maxlength="20" required></label>
      <label>태어난 해<input name="birth_year" type="number" min="1950" max="2015" required></label>
    </div>
    <label>캠퍼스</label>${chips('campus', CAMPUSES, [], true)}
    <label>성별</label>${chips('gender', GENDERS, [], true)}
    <label class="check"><input type="checkbox" name="terms">이용약관에 동의해요 (필수)</label>
    <label class="check"><input type="checkbox" name="privacy">개인정보 처리방침에 동의해요 (필수) <button type="button" id="showPrivacy">내용 보기</button></label>
    <label class="check"><input type="checkbox" name="community">커뮤니티 운영정책에 동의해요 (필수)</label>
  </div>
  <p class="error"></p>
  <div class="flex"><button type="button" id="back" hidden>이전</button><button class="primary" id="go">인증 코드 받기</button></div></form>`;
