// 휴대폰 보안 저장소 대신 메모리에 둔다. 화면을 열거나 새로 고칠 때마다 고른 가상 회원으로 로그인한다.
export const WHO = new URLSearchParams(location.search).get('who') ?? '0';

let saved; // undefined = 아직 로그인 전, null = 로그아웃함

export async function getGenericPassword() {
  if (saved === undefined) {
    const res = await fetch(`/demo/session?who=${encodeURIComponent(WHO)}`, { method: 'POST' });
    saved = res.ok ? await res.text() : null;
  }
  return saved ? { password: saved } : false;
}
export async function setGenericPassword(_, password) {
  saved = password;
}
export async function resetGenericPassword() {
  saved = null;
}
