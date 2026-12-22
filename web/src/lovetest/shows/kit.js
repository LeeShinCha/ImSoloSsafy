// 화면(shows)들이 함께 쓰는 뒷일. 보이는 모양은 여기에 두지 않는다.
import { wrap } from '../card.js';

/** 글꼴을 뒤에서 받아 쓴다. CSP 때문에 글꼴 파일 대신 필요한 글자만 추린 글자 묶음(fonts/*.js)을 읽는다. 못 받으면 기기 글꼴로 나온다. */
export function font(family, module) {
  if (typeof FontFace === 'undefined') return Promise.resolve();
  return module
    .then(async ({ default: base64 }) => {
      const bytes = Uint8Array.from(atob(base64), c => c.charCodeAt(0));
      document.fonts.add(await new FontFace(family, bytes, { display: 'swap' }).load());
    })
    .catch(() => {});
}

/** 다음 장면에서 쓸 그림을 미리 받는다. 하나가 실패해도 멈추지 않고, 오래 걸리면 기다리지 않는다. */
export function preload(urls, limit = 2500) {
  const all = urls.map(url => {
    const image = new Image();
    image.src = url;
    return image.decode?.().catch(() => {});
  });
  return Promise.race([Promise.all(all), new Promise(done => setTimeout(done, limit))]);
}

export const picture = url =>
  new Promise((done, fail) => {
    const image = new Image();
    image.onload = () => done(image);
    image.onerror = () => fail(new Error(url));
    image.src = url;
  });

/** 공유와 저장 단추. 상태 줄(status)에 결과를 알리고, 복사도 안 되면 글상자(manual)를 연다. */
export function bindKeep(game, section, draw) {
  const status = section.querySelector('[data-status]');
  const manual = section.querySelector('[data-manual]');
  const say = text => { if (status.isConnected) status.textContent = text; };
  section.querySelector('[data-share]').onclick = async () => {
    const { how, text } = await game.share();
    if (how === 'shared' || how === 'copied') say(how === 'copied' ? '문구를 복사했어요. 붙여 넣어 보내세요.' : '보냈어요.');
    if (how === 'manual') {
      manual.hidden = false;
      manual.value = text;
      manual.focus();
      manual.select();
      say('아래 문구를 길게 눌러 복사하세요.');
    }
  };
  const save = section.querySelector('[data-save]');
  save.onclick = async () => {
    save.disabled = true;
    say('그림을 만들고 있어요.');
    try {
      await game.saveCard(await draw());
      say('그림을 저장했어요.');
    } catch {
      say('그림을 만들지 못했어요. 다시 눌러 주세요.');
    }
    save.disabled = false;
  };
}

/** 캔버스에 여러 줄 글을 쓰고 마지막 줄의 y 를 돌려준다. */
export function write(ctx, text, { x, y, width, size, line = 1.4, limit = 9 }) {
  const all = wrap(t => ctx.measureText(t).width, text, width);
  const lines = all.slice(0, limit);
  if (all.length > limit) lines[limit - 1] = `${lines[limit - 1].slice(0, -1)}…`;
  lines.forEach((t, i) => ctx.fillText(t, x, y + i * size * line));
  return y + (lines.length - 1) * size * line;
}

export function canvas(width, height) {
  const el = document.createElement('canvas');
  el.width = width;
  el.height = height;
  return [el, el.getContext('2d')];
}

/** 같은 자리에서는 늘 같은 값이 나오는 0~1 */
export const dice = (n, salt = 0) => {
  const v = Math.sin(n * 127.1 + salt * 311.7 + 1) * 43758.5453;
  return v - Math.floor(v);
};

/** 장면 자료가 준 글에서 쓰는 단추 이름표 */
export const pauseLabel = game => (game.still() ? '움직임 켜기' : '움직임 멈추기');

/**
 * 차례대로 보여 주기. steps 는 [앞 단계에서 기다릴 ms, fn] 묶음이다.
 * step() 은 다음 단계를 바로 보여 주고 나머지 박자는 그대로 잇는다. skip() 은 남은 것을 한꺼번에 보여 준다.
 * 움직임을 멈춘 상태면 처음부터 다 보여 준다.
 */
export function sequence(game) {
  let rest = [];
  let cancel = null;
  const wait = () => { cancel = rest.length ? game.later(run, rest[0][0]) : null; };
  function run() {
    rest.shift()[1]();
    wait();
  }
  const self = {
    get playing() { return rest.length > 0; },
    stop() {
      cancel?.();
      cancel = null;
      rest = [];
    },
    play(steps) {
      self.stop();
      rest = [...steps];
      if (game.still()) self.skip();
      else wait();
    },
    step() {
      if (!rest.length) return;
      cancel?.();
      run();
    },
    skip() {
      cancel?.();
      while (rest.length) rest.shift()[1]();
    },
  };
  return self;
}
