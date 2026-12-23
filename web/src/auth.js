// 로그인·가입 (설계 2.1). 로그인 전에 20문답을 풀고 오면(waiting) 결과를 보려면 가입하라고 알린다.
// 이메일 → 메일로 받은 인증 코드 → 처음이면 기본 정보와 필수 동의 3개. 체험 서버에서는 가상 회원으로 바로 들어갈 수 있다.
import { api, ApiError, tokens } from './api.js';
import { signupBasics, profileOptions } from './welcome-profile.js';
import { createStage, guestPage } from './journey.js';
import { GENDERS } from '../../app/src/labels.ts';
import { privacyHtml } from './privacy.js';
import { $, busy, chips, chosen, esc, modal } from './ui.js';

// 같은 탭에서 바로 재로그인하면 재발송 제한 때문에 이미 사용한 메일이 다시 보일 수 있다.
// 서버와 같은 60초 동안만 요청 시각을 기억한다. 코드와 이메일은 브라우저 저장소에 쓰지 않는다.
const usedUntil = new Map();
const lead = waiting =>
  waiting
    ? `${LETTER}<div class="eyebrow">20문답 완료</div><h1>로그인하고 내 캐릭터 보기</h1>
    <p>처음이라면 이메일 인증 후 가입해 주세요.</p>`
    : '<div class="eyebrow">나는 쏠로싸피</div><h1>기존 회원 로그인</h1>';

export async function loginPage(app, done, { waiting = false, onTest } = {}) {
  let demo = [];
  try {
    const r = await fetch('/demo/members');
    demo = r.ok ? await r.json() : [];
  } catch {
    demo = [];
  }
  if (!app.isConnected) return; // 기다리는 사이 화면이 바뀌었으면 떼어 낸 화면에 그리지 않는다
  let requestedAt = 0;
  const finish = (pair, stage) => {
    if (!app.isConnected) return;
    const until = requestedAt + 60000;
    if (until > Date.now()) {
      const address = f.email.value.trim().toLowerCase();
      usedUntil.set(address, until);
      setTimeout(() => usedUntil.delete(address), until - Date.now());
    }
    tokens.set(pair);
    done(Boolean(pair.is_new_user), stage);
  };
  app.innerHTML = `<div class="login${waiting ? ' has-result' : ''}"><div class="login-title">${lead(waiting)}</div>${formHtml}
    <p class="entry-test">${
      waiting
        ? '<a href="#home">답 다시 보기</a><button type="button" id="entryTest">처음부터 답하기</button>'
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
  let draft = {};
  let draftEmail;
  const show = n => {
    step = n;
    $('.login-title', app).innerHTML = n === 3 ? '<div class="eyebrow">이메일 인증 완료</div><h1>애정촌 가입</h1>' : lead(waiting);
    $('.entry-test', app).hidden = n === 3;
    const demoPanel = app.querySelector('.login details');
    if (demoPanel) demoPanel.hidden = n === 3;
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
    f.querySelector(`[data-step="${n}"] input`).focus({ preventScroll: n === 3 });
  };
  if (!waiting) f.email.placeholder = '가입한 이메일 주소';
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
        const seconds = Math.ceil(((usedUntil.get(email.toLowerCase()) ?? 0) - Date.now()) / 1000);
        if (seconds > 0) throw new ApiError('FORM', `이미 사용한 코드예요. ${seconds}초 후 새 코드를 요청해 주세요.`, 429);
        await api.post('/auth/otp', { email }, { auth: false });
        requestedAt = Date.now();
        f.code.value = '';
        $('#demoCode').textContent = demo.length ? await demoCode(email) : '';
        show(2);
        return;
      }
      const code = f.code.value.trim();
      if (step === 2) {
        try {
          finish(await api.post('/auth/verify', { email, code }, { auth: false }));
        } catch (err) {
          if (!(err instanceof ApiError && err.code === 'SIGNUP_REQUIRED')) throw err;
          if (!waiting) {
            // 기존 회원 경로로 이메일을 인증한 신규 회원은 폼을 유지해 재로그인 없이 이어 간다.
            const quiz = document.createElement('div');
            const login = f.closest('.login');
            login.hidden = true;
            app.append(quiz);
            await guestPage(quiz, true);
            if (!app.isConnected) return;
            quiz.remove();
            login.hidden = false;
            waiting = true;
          }
          show(3);
        }
        return;
      }
      const [gender] = chosen('gender', f);
      if (!gender) throw new ApiError('FORM', '성별을 골라 주세요.', 422);
      if (!(f.terms.checked && f.privacy.checked && f.community.checked)) throw new ApiError('FORM', '필수 동의 3개에 모두 체크해 주세요.', 422);
      const limits = await profileOptions();
      if (!app.isConnected) return;
      if (draftEmail !== email) draft = {};
      draftEmail = email;
      const stage = createStage();
      const login = f.closest('.login');
      login.hidden = true;
      app.append(stage);
      const close = () => {
        stage.remove();
        login.hidden = false;
        $('#go', f).focus();
      };
      signupBasics(stage.querySelector('.stage-work'), limits, close, async basics => {
        const signup = { ...basics, gender, terms_agreed: true, privacy_agreed: true, community_policy_agreed: true };
        try {
          const pair = await api.post('/auth/verify', { email, code, signup }, { auth: false });
          finish(pair, stage);
        } catch (err) {
          if (err.code !== 'OTP_INVALID') throw err;
          close();
          show(1);
          f.code.value = '';
          f.querySelector('.error').textContent = '인증 시간이 지났어요. 코드를 다시 받으면 입력한 정보로 이어갈 수 있어요.';
        }
      }, draft);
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
  <div data-step="1"><label>이메일 아이디<input name="email" type="email" required autocomplete="username"></label></div>
  <div data-step="2" hidden>
    <p>인증 코드 6자리 · 유효 시간 5분 · 재요청 1분 후</p><p class="muted" id="demoCode"></p>
    <label>인증 코드<input name="code" inputmode="numeric" maxlength="6" minlength="6" required autocomplete="one-time-code"></label>
  </div>
  <div data-step="3" hidden>
    <label>성별</label>${chips('gender', GENDERS, [], true)}
    <label class="check"><input type="checkbox" name="terms">이용약관에 동의해요 (필수)</label>
    <label class="check"><input type="checkbox" name="privacy">개인정보 처리방침에 동의해요 (필수) <button type="button" id="showPrivacy">내용 보기</button></label>
    <label class="check"><input type="checkbox" name="community">커뮤니티 운영정책에 동의해요 (필수)</label>
  </div>
  <p class="error"></p>
  <div class="flex"><button type="button" id="back" hidden>이전</button><button class="primary" id="go">인증 코드 받기</button></div></form>`;
