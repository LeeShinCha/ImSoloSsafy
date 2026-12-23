// 로그인 전에 푸는 유형 테스트 20문항의 답과, 처음 들어온 사람을 어디부터 안내할지.
// 답은 이 탭에만 있고 서버로 가지 않는다. 이 탭에서 로그인하면 그 사람의 답으로 내고, 로그아웃하면 지운다.
import { clearDrafts } from './drafts.js';

export const GUEST_DRAFT = 'guest.love'; // quizDraft 이름
const PREFIX = 'solossafy.draft.';
const DRAFT = PREFIX + GUEST_DRAFT;
const OWNED = `${PREFIX}guest.owned`; // 이 탭에서 로그인한 사람의 답이라는 표시
const UNSEEN = `${PREFIX}result.unseen`; // 냈지만 아직 결과 화면을 넘기지 않았다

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

export const joining = flag('solossafy.joining');
export const profilePending = flag(PREFIX + 'profile.pending');
export const resultUnseen = flag(UNSEEN);
const owned = flag(OWNED);

const draft = () => {
  try {
    return JSON.parse(read(DRAFT));
  } catch {
    return null;
  }
};
export const hasGuestDraft = () => Boolean(draft()?.ids?.length);
/** 20문항을 모두 답했으면 서버에 낼 모양의 답, 아니면 null */
export function guestAnswers() {
  const saved = draft();
  return saved?.ids?.length && saved.ids.every(id => Number.isInteger(saved.answers?.[id]))
    ? saved.ids.map(id => ({ question_id: id, choice: saved.answers[id] }))
    : null;
}
/** 저장소가 꺼져 있어도 가입 화면으로 답을 가져가게 마지막에 한 번 더 넣어 둔다. */
export const holdGuest = (ids, answers) => write(DRAFT, JSON.stringify({ ids, answers, step: ids.length - 1 }));
export function dropGuest() {
  write(DRAFT, null);
  owned.set(false);
}
/** 이 탭에서 방금 로그인했다. 로그인 전에 고른 답은 이 사람의 답이다. */
export function claimGuest() {
  owned.set(Boolean(draft()));
}
/** 로그인한 사람의 답인지 알 수 없으면(다른 탭에서 로그인) 지운다. */
export const dropStrangers = () => owned.get() || dropGuest();
/** 로그인한 사람이 끝까지 고른 답 */
export const claimedAnswers = () => (owned.get() ? guestAnswers() : null);
/** 로그아웃하거나 로그인이 풀렸다. 다음 사람에게 아무것도 남기지 않는다. */
export function leaveGuest() {
  clearDrafts();
  dropGuest();
  profilePending.set(false);
  resultUnseen.set(false);
}
