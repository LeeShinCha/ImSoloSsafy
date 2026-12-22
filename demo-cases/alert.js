// 브라우저용 Alert. react-native-web 의 Alert.alert 는 아무 일도 하지 않아, 확인 창을 거치는 버튼(커플 답 제출·연결 끊기·삭제 등)이 눌러도 반응이 없었다.
// 휴대폰과 같은 모양의 인자(title, message, buttons, options)를 받는다. 글은 textContent 로만 넣는다.
const css = (el, text) => {
  el.style.cssText = text;
  return el;
};

function alert(title, message, buttons, options) {
  const list = buttons?.length ? buttons : [{ text: '확인' }];
  const before = document.activeElement;
  const back = css(document.createElement('div'),
    'position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.45)');
  const box = css(document.createElement('div'),
    'box-sizing:border-box;width:min(320px,88vw);padding:20px;border-radius:14px;background:#fff;color:#111;font:15px/1.5 system-ui,sans-serif');
  box.setAttribute('role', 'alertdialog');
  box.setAttribute('aria-modal', 'true');
  box.setAttribute('aria-label', title || message || '알림');

  const close = done => {
    document.removeEventListener('keydown', onKey, true);
    back.remove();
    before?.focus?.();
    done?.();
  };
  const cancel = list.find(b => b.style === 'cancel');
  const dismiss = () => {
    if (cancel) close(cancel.onPress);
    else if (options?.cancelable) close(options.onDismiss);
  };
  const onKey = e => {
    if (e.key === 'Escape') {
      e.stopPropagation();
      dismiss();
    }
  };

  if (title) {
    const h = css(document.createElement('div'), 'font-weight:700;font-size:17px');
    h.textContent = title;
    box.append(h);
  }
  if (message) {
    const p = css(document.createElement('div'), 'margin-top:8px;white-space:pre-wrap');
    p.textContent = message;
    box.append(p);
  }
  const row = css(document.createElement('div'),
    `display:flex;gap:8px;margin-top:18px;${list.length > 2 ? 'flex-direction:column' : 'justify-content:flex-end'}`);
  for (const b of list) {
    const color = b.style === 'destructive' ? '#c62828' : b.style === 'cancel' ? '#555' : '#1f5fd0';
    const el = css(document.createElement('button'),
      `padding:10px 16px;border:1px solid #ddd;border-radius:10px;background:#fff;color:${color};font:600 15px system-ui,sans-serif;cursor:pointer`);
    el.type = 'button';
    el.textContent = b.text ?? '확인';
    el.onclick = () => close(b.onPress);
    row.append(el);
  }
  box.append(row);
  back.append(box);
  back.onclick = e => {
    if (e.target === back) dismiss();
  };
  document.addEventListener('keydown', onKey, true);
  document.body.append(back);
  row.firstChild.focus();
}

export default { alert };
