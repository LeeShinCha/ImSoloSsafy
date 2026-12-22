// 자료의 문장을 메신저 말풍선으로 나눈다. 문구는 바꾸지 않는다.

/** 반응 글: 따옴표 안은 상대가 보낸 말, 밖은 지문 */
export function reply(text) {
  return text.split(/(“[^”]*”)/).map(part => part.trim()).filter(Boolean)
    .map(part => (part.startsWith('“') ? { said: true, text: part.slice(1, -1) } : { said: false, text: part }));
}

/** 고른 답: 따옴표가 있으면 그 말만 보낸다. 말이 아니라 행동이면 action. */
export function sent(label) {
  const quoted = label.match(/“([^”]*)”/)?.[1];
  if (quoted) return { text: quoted, tag: label.startsWith('개인 대화로') ? '개인 대화' : '', action: false };
  return { text: label, tag: '', action: /다\.$/.test(label) };
}
