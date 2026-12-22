// 진행 기록. 고른 답과 자리만 이 브라우저 탭에 둔다. 서버로 보내지 않는다.
// drafts.js 와 같은 앞머리라 로그아웃·계정 전환 때 함께 지워진다. 작품마다 따로 둔다.
const keyOf = id => `solossafy.draft.lovetest.${id}`;

export function read(id) {
  try {
    return JSON.parse(sessionStorage.getItem(keyOf(id)));
  } catch {
    return null;
  }
}

export function write(id, value) {
  try {
    if (value) sessionStorage.setItem(keyOf(id), JSON.stringify(value));
    else sessionStorage.removeItem(keyOf(id));
  } catch {
    // 저장소가 꺼져 있어도 이 화면에서는 계속할 수 있다
  }
}
