// 결과 그림을 만들 때 여섯 테스트가 함께 쓰는 것: 줄 나누기와 내려받기. 그림 자체는 shows/<id>/ 에서 저마다 그린다.

/** 폭에 맞춰 낱말 단위로 줄을 나눈다. 한 낱말이 길면 글자 단위로 자른다. */
export function wrap(measure, text, width) {
  const lines = [];
  let line = '';
  for (const word of text.split(/\s+/)) {
    const joined = line ? `${line} ${word}` : word;
    if (measure(joined) <= width) {
      line = joined;
      continue;
    }
    if (line) lines.push(line);
    line = '';
    for (const letter of word) {
      if (line && measure(line + letter) > width) {
        lines.push(line);
        line = '';
      }
      line += letter;
    }
  }
  if (line) lines.push(line);
  return lines;
}

export function download(blob, name) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
