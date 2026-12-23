// 쓰던 글을 화면이 바뀌는 그 순간에만 옆 화면에 넘긴다.
// 플러스 화면에서 위쪽 '뒤로' 를 누르면 글쓰기 화면이 통째로 닫혀(뒤로 버튼은 공용 스택의 것) 쓰던 글이 사라진다. 그래서 사연 홈이 받아 두었다가 이어 쓰게 한다.
// 받을 화면은 처음 그릴 때 읽고, 넘긴 화면은 닫히면서 비운다. 저장소·로그·이동 params 에는 넣지 않으므로 로그아웃하면 화면과 함께 사라진다.
export type Cast = 'TWO' | 'MANY';
export type Draft = {
  f: { title: string; event: string; own_view: string; partner_view: string; background: string; question: string; relationship_period: string };
  cast: Cast; count: string;
};
export const EMPTY_FIELDS: Draft['f'] = { title: '', event: '', own_view: '', partner_view: '', background: '', question: '', relationship_period: '' };

let parked: Draft | null = null;
/** 넘길 글을 둔다. 빈 글이면 둘 것이 없다. */
export const park = (d: Draft | null) => { parked = d && Object.values(d.f).some(v => v.trim()) ? d : null; };
export const parkedDraft = () => parked;
