// 문지기 대화창. 답을 고르면 다음으로 넘어간다. 첫 인트로는 한 글자씩, 가입 뒤 안내와 질문은 한 번에 나온다.
import { themeImage } from './theme.js';

export const talkHtml = `<div class="intro-dialogue">
  <div class="intro-speaker-row">
    <span class="intro-speaker">문지기</span>
    <span class="intro-step"></span>
    <button type="button" class="intro-skip">대사 바로 보기 <span aria-hidden="true">»</span></button>
  </div>
  <p class="intro-line" aria-hidden="true"><span class="intro-line-space"></span><span class="intro-line-text"></span></p>
  <div class="intro-choices"><div class="intro-actions" hidden></div></div>
</div>
<div class="intro-status" role="status"></div>`;

export const guardHtml = () => themeImage('guard', 'class="intro-guard"');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');

/** instant면 타자 효과 없이 대사와 선택지를 바로 보여 준다. */
export function talker(root, instant = false) {
  const panel = root.querySelector('.intro-dialogue');
  const skip = panel.querySelector('.intro-skip');
  const space = panel.querySelector('.intro-line-space');
  const text = panel.querySelector('.intro-line-text');
  const actions = panel.querySelector('.intro-actions');
  const status = root.querySelector('.intro-status');
  let timer;
  let current;

  const reveal = () => {
    if (!current || !panel.classList.contains('typing')) return;
    clearTimeout(timer);
    text.textContent = current.line;
    status.textContent = current.line;
    panel.classList.remove('typing');
    actions.replaceChildren(
      ...current.options.map((label, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'intro-choice';
        button.dataset.choice = index;
        const name = document.createElement('span');
        name.className = 'intro-option';
        name.textContent = label;
        const arrow = document.createElement('span');
        arrow.setAttribute('aria-hidden', 'true');
        arrow.textContent = '›';
        button.append(name, arrow);
        return button;
      }),
    );
    actions.dataset.count = current.options.length;
    actions.hidden = false;
    skip.hidden = true;
    actions.querySelector('button')?.focus({ preventScroll: true });
  };

  skip.onclick = reveal;
  actions.onclick = event => {
    const button = event.target.closest('[data-choice]');
    if (!button || actions.hidden) return;
    actions.hidden = true;
    current.done(Number(button.dataset.choice));
  };

  return {
    panel,
    status,
    /** 대사를 보여 주고 고른 번호를 돌려준다. */
    ask(line, options, step = '', delay = 120) {
      clearTimeout(timer);
      return new Promise(done => {
        current = { line, options, done };
        const letters = Array.from(line);
        let i = 0;
        panel.querySelector('.intro-step').textContent = step;
        space.textContent = line;
        text.textContent = '';
        status.textContent = '';
        panel.classList.add('typing');
        actions.hidden = true;
        skip.hidden = false;
        if (instant || reduced.matches) {
          reveal();
          return;
        }
        skip.focus({ preventScroll: true });
        const next = () => {
          text.textContent += letters[i++];
          timer = setTimeout(i === letters.length ? reveal : next, i === letters.length ? 180 : 55);
        };
        timer = setTimeout(next, delay);
      });
    },
    stop: () => clearTimeout(timer),
  };
}
