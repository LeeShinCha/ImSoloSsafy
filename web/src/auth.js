// 로그인·가입: SSAFY 이메일 → 인증 코드 → (처음이면) 가입 정보와 필수 동의 3개. 체험 서버에서는 가상 회원으로 바로 들어갈 수 있다.
import { api, ApiError, tokens } from './api.js';
import { CAMPUSES, GENDERS } from '../../app/src/labels.ts';
import { privacyHtml } from './privacy.js';
import { $, busy, chips, chosen, esc, modal } from './ui.js';

export async function loginPage(app, done) {
  let demo = [];
  try {
    const r = await fetch('/demo/members');
    demo = r.ok ? await r.json() : [];
  } catch {
    demo = [];
  }
  app.innerHTML = `<div class="login">
    <div class="eyebrow">✧　Romance salon</div><h1>나는 쏠로싸피</h1>
    <p class="muted">SSAFY 교육생만 들어올 수 있는 살롱이에요.</p>
    ${
      demo.length
        ? `<div class="box"><h3>체험용 가상 회원으로 들어가기</h3><div class="demo-bar">${demo
            .map(m => `<button type="button" data-who="${esc(m.who)}">${esc(m.label)}</button>`)
            .join('')}</div><small>체험 서버에서만 보이는 버튼이에요.</small><p class="error"></p></div>`
        : ''
    }
    <form class="box" id="otpForm"><h3>이메일로 들어가기</h3>
      <label>SSAFY 이메일<input name="email" type="email" required autocomplete="email"></label>
      <button class="primary">인증 코드 받기</button><p class="error"></p></form>
    <form class="box" id="codeForm" hidden><h3>인증 코드</h3><p class="muted">메일로 받은 6자리 코드를 넣어 주세요. 5분 동안 쓸 수 있어요.</p>
      <label>인증 코드<input name="code" inputmode="numeric" maxlength="6" required autocomplete="one-time-code"></label>
      <button class="primary">확인</button><p class="error"></p></form>
    <form class="box" id="signupForm" hidden><h3>처음 오셨네요</h3><p class="muted">실명·반은 다른 사람에게 보이는 곳이 정해져 있어요. 반은 카드에 보이지 않아요.</p>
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
      <button class="primary">가입하기</button><p class="error"></p></form>
  </div>`;

  let email = '';
  let code = '';
  const finish = pair => {
    tokens.set(pair);
    done();
  };
  app.querySelectorAll('[data-who]').forEach(btn => {
    btn.onclick = () =>
      busy(btn, async () => {
        const r = await fetch(`/demo/session?who=${encodeURIComponent(btn.dataset.who)}`, { method: 'POST' });
        if (!r.ok) {
          throw new ApiError('HTTP_ERROR', '체험 로그인에 실패했어요.', r.status);
        }
        finish(await r.json());
      });
  });
  $('#otpForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button'), async () => {
      email = f.email.value.trim();
      await api.post('/auth/otp', { email }, { auth: false });
      $('#codeForm').hidden = false;
      $('#codeForm').code.focus();
    });
  };
  $('#codeForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button'), async () => {
      code = f.code.value.trim();
      try {
        finish(await api.post('/auth/verify', { email, code }, { auth: false }));
      } catch (err) {
        if (err instanceof ApiError && err.code === 'SIGNUP_REQUIRED') {
          $('#signupForm').hidden = false;
          $('#signupForm').scrollIntoView({ behavior: 'smooth' });
          return;
        }
        throw err;
      }
    });
  };
  $('#showPrivacy').onclick = e => {
    e.preventDefault(); // 체크박스가 같이 눌리지 않게
    modal(privacyHtml());
  };
  $('#signupForm').onsubmit = e => {
    e.preventDefault();
    const f = e.currentTarget;
    busy(f.querySelector('button'), async () => {
      const [campus] = chosen('campus', f);
      const [gender] = chosen('gender', f);
      if (!campus || !gender) {
        throw new ApiError('VALIDATION_ERROR', '캠퍼스와 성별을 골라 주세요.', 422);
      }
      if (!(f.terms.checked && f.privacy.checked && f.community.checked)) {
        throw new ApiError('CONSENT_REQUIRED', '필수 동의 3개에 모두 체크해 주세요.', 403);
      }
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
