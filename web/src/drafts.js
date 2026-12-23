// 현재 탭에서만 유지하고 로그아웃·계정 전환·제출 시 제거한다.
const prefix = 'solossafy.draft.';
/** keepGuest: 로그인 전에 푼 20문답(guest.js)만 남긴다. 이 탭에서 방금 로그인한 사람의 답이다. */
export function clearDrafts({ keepGuest = false } = {}) {
  try {
    for (const key of Object.keys(sessionStorage)) {
      if (key.startsWith(prefix) && !(keepGuest && key.startsWith(`${prefix}guest.`))) sessionStorage.removeItem(key);
    }
  } catch { /* 저장소 없이 진행 가능 */ }
}

export function quizDraft(name, pool, pick = () => pool) {
  const key = prefix + name;
  let saved;
  try { saved = JSON.parse(sessionStorage.getItem(key)); } catch { /* 새로 시작 */ }
  const byId = new Map(pool.map(q => [q.id, q]));
  const fresh = pick();
  const valid = saved?.ids?.length === fresh.length && saved.ids.every(id => byId.has(id))
    && Number.isInteger(saved.step) && saved.step >= 0 && saved.step < fresh.length;
  const questions = valid ? saved.ids.map(id => byId.get(id)) : fresh;
  const ids = questions.map(q => q.id);
  const answers = valid ? saved.answers : {};
  return {
    questions, answers, step: valid ? saved.step : 0,
    save(step) {
      try { sessionStorage.setItem(key, JSON.stringify({ids,answers,step})); } catch { /* 탭 저장 비활성 */ }
    },
    clear() {
      try { sessionStorage.removeItem(key); } catch { /* 탭 저장 비활성 */ }
    },
  };
}
