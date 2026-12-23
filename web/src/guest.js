// 이메일 인증을 마친 새 회원이 가입하기 전까지 이 탭에만 두는 것: 인증, 유형 테스트 20문항의 답, 입주 신청서.
// 신청서를 다 쓰면 가입하면서 답을 서버에 내고 지운다. 도중에 새로 고쳐도 이어서 하고, 나가면 모두 지운다.
import { clearDrafts } from './drafts.js';

export const GUEST_DRAFT = 'guest.love'; // quizDraft 이름
const PREFIX = 'solossafy.draft.';
const DRAFT = PREFIX + GUEST_DRAFT;
const SIGNUP = `${PREFIX}guest.signup`; // { email, code, gender }. 인증 시간이 지나면 code만 비운다
const APPLY = `${PREFIX}guest.apply`; // { values, step }
const OWNED = `${PREFIX}guest.owned`; // 이 탭에서 가입한 사람의 답이라는 표시
const UNSEEN = `${PREFIX}result.unseen`; // 답을 냈지만 아직 결과를 보여 주지 않았다

const memory = new Map(); // 저장소가 꺼진 브라우저: 새로 고치기 전까지만 기억한다
const read = key => {
  try {
    return sessionStorage.getItem(key) ?? memory.get(key) ?? null;
  } catch {
    return memory.get(key) ?? null;
  }
};
const write = (key, value) => {
  if (value === null) memory.delete(key);
  else memory.set(key, value);
  try {
    if (value === null) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, value);
  } catch {
    // 위의 기억만 쓴다
  }
};
const flag = key => ({ get: () => read(key) === '1', set: on => write(key, on ? '1' : null) });
const json = key => ({
  get: () => {
    try {
      return JSON.parse(read(key));
    } catch {
      return null;
    }
  },
  set: value => write(key, value && JSON.stringify(value)),
});

export const resultUnseen = flag(UNSEEN);
export const signupPass = json(SIGNUP);
export const paperDraft = json(APPLY);
const owned = flag(OWNED);
const draft = json(DRAFT);

/** 이메일 인증과 동의를 마쳐서 20문답과 신청서를 할 수 있나 */
export const passed = () => Boolean(signupPass.get()?.code);
/** 인증 시간이 지났다. 답과 신청서는 그대로 두고 코드만 다시 받게 한다. */
export const expirePass = () => signupPass.set({ ...signupPass.get(), code: null });

/** 한 문항이라도 답했나 */
export const guestStarted = () => Object.keys(draft.get()?.answers ?? {}).length > 0;
/** 20문항을 모두 답했으면 서버에 낼 모양의 답, 아니면 null */
export function guestAnswers() {
  const saved = draft.get();
  return saved?.ids?.length && saved.ids.every(id => Number.isInteger(saved.answers?.[id]))
    ? saved.ids.map(id => ({ question_id: id, choice: saved.answers[id] }))
    : null;
}
/** 저장소가 꺼져 있어도 신청서까지 답을 가져가게 마지막에 한 번 더 넣어 둔다. */
export const holdGuest = (ids, answers) => draft.set({ ids, answers, step: ids.length - 1 });
/** 가입 전에 남긴 것을 모두 지운다. */
export function dropGuest() {
  for (const key of [DRAFT, SIGNUP, APPLY, OWNED]) write(key, null);
}
/** 이 탭에서 방금 가입했다. 답은 이 사람의 것이고, 인증과 신청서는 다 썼다. */
export function claimGuest() {
  signupPass.set(null);
  paperDraft.set(null);
  owned.set(true);
}
/** 로그인한 사람의 답인지 알 수 없으면(다른 탭에서 로그인) 지운다. */
export const dropStrangers = () => owned.get() || dropGuest();
/** 가입한 사람이 끝까지 고른 답. 아직 서버에 내지 못했을 때만 남아 있다. */
export const claimedAnswers = () => (owned.get() ? guestAnswers() : null);
/** 로그아웃하거나 로그인이 풀렸다. 다음 사람에게 아무것도 남기지 않는다. */
export function leaveGuest() {
  clearDrafts();
  dropGuest();
  resultUnseen.set(false);
}
