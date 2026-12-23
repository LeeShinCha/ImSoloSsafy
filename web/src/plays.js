// 다양한 테스트: 소개팅 시뮬레이션, 조선판 로맨스, 사랑의 언어, 커플 논쟁. 테스트 → 세부 컨셉 → (소개팅은 남녀) → 문항 → 결과.
// 솔로·커플 모두 할 수 있다. 결과는 재미로 보는 것이라 서버에 보내지 않고 이 브라우저에만 회원별로 적어 둔다.
import { LOVE_TYPES } from '../../app/src/content/loveTypes.ts';
import { quizDraft } from './drafts.js';
import { questionMotion } from './motion.js';
import { memberKey } from './news.js';
import { blind } from './plays/blind.js';
import { debate } from './plays/debate.js';
import { joseon } from './plays/joseon.js';
import { love } from './plays/love.js';
import { fillShelf, lovetestShelf } from './lovetests.js';
import { themeArt } from './theme.js';
import { bar, esc, head } from './ui.js';

const PLAYS = [blind, joseon, love, debate];
const GENDER = { MALE: '남자', FEMALE: '여자' };
const picture = (key, cls) => `<img class="${cls}" data-theme-art="${key}" src="${themeArt(key)}" alt="" loading="lazy">`;
const link = (href, label) => `<a href="${href}">${esc(label)}</a>`;

/** 테스트 카드. 광장과 전체 목록에서 함께 쓴다. */
const TILES = [
  ['#test', '연애 유형 테스트', '이상형 20문항으로 찾는 나의 캐릭터', 'character-M04'],
  ['#values', '가치관 테스트', '괜찮다, 안 괜찮다로 답하는 20문항', 'character-F01'],
  ...PLAYS.map(p => [`#play/${p.id}`, p.title, p.sub, p.art]),
  ['#balance', '오늘의 밸런스 게임', '오늘 고른 답과 모두의 선택', 'character-M08'],
  ['#daily', '오늘의 질문', '하루 세 가지 질문', 'character-F09'],
];
export const testTiles = () =>
  `<div class="play-tiles">${TILES.map(
    ([href, title, sub, art]) =>
      `<a class="play-tile" href="${href}">${picture(art, 'play-tile-art')}<span><strong>${esc(title)}</strong><small>${esc(sub)}</small></span></a>`,
  ).join('')}</div>`;

// ---------- 지난 결과 ----------
const storeKey = () => `solossafy.play.${memberKey()}`;
const readAll = () => {
  try {
    return JSON.parse(localStorage.getItem(storeKey())) ?? {};
  } catch {
    return {};
  }
};
const remember = (path, answers) => {
  try {
    localStorage.setItem(storeKey(), JSON.stringify({ ...readAll(), [path]: answers }));
  } catch {
    // 저장소를 못 쓰면 이번 화면에서만 결과를 본다
  }
};
const recall = (path, questions) => {
  const saved = readAll()[path];
  const usable = Array.isArray(saved) && saved.length === questions.length && saved.every((a, i) => Number.isInteger(a) && questions[i].options[a]);
  return usable ? saved : null;
};

// ---------- 문항과 채점 ----------
/** 자료를 한 모양으로 맞춘다. 보기 순서는 문항마다 돌려서 같은 자리에 같은 성향이 오지 않게 한다. */
function questionsOf(concept, gender) {
  const story = concept.stories?.[gender];
  const rows = story
    ? story.steps.map(([scene, lines, body, options]) => ({ scene, lines, body, options: options.map(([label, after]) => ({ label, after })) }))
    : concept.questions.map(([body, ...labels]) => ({ body, options: labels.map(label => ({ label })) }));
  return rows.map((q, id) => {
    const n = q.options.length;
    const start = concept.levels ? 0 : (id * 2 + Math.floor(id / n)) % n;
    return { ...q, id, order: q.options.map((_, i) => (i + start) % n) };
  });
}

function resultOf(concept, answers) {
  if (concept.levels) {
    const percent = Math.round((100 * answers.reduce((sum, a) => sum + 2 - a, 0)) / (2 * answers.length));
    const [, name, story] = concept.levels.find(([from]) => percent >= from);
    const info = LOVE_TYPES[concept.type];
    return { name, tags: `${info.label} ${percent}%`, story, bars: [[info.label, percent, true]], more: [['연인이 이렇게 해 주면 좋아요', info.tip], ['살펴볼 점', info.caution]] };
  }
  const count = concept.axes.map((axis, i) => [axis, answers.filter(a => a === i).length]).sort((a, b) => b[1] - a[1]);
  const percent = n => Math.round((100 * n) / answers.length);
  const label = axis => (concept.loveTypes ? LOVE_TYPES[axis].label : concept.labels[axis]);
  const ties = count.filter(([, n]) => n === count[0][1]).map(([axis]) => label(axis));
  const tie = ties.length > 1 ? [['점수가 같아요', `${ties.join(', ')} 성향이 똑같이 나왔어요. 상황에 따라 다른 모습이 나와요.`]] : [];
  if (concept.loveTypes) {
    const [first, second] = count.map(([axis]) => LOVE_TYPES[axis]);
    return {
      name: `${first.label} · ${first.character}`,
      tags: first.tags.join(' '),
      story: `${first.summary} ${first.style}`,
      bars: count.map(([axis, n]) => [label(axis), percent(n), n === count[0][1]]),
      more: [['좋은 점', first.strength], ['연인이 이렇게 해 주면 좋아요', first.tip], ['두 번째로 크게 들리는 언어', `${second.label}: ${second.summary}`], ...tie],
    };
  }
  const type = concept.even && count[0][1] - count[1][1] <= 1 ? concept.even : count[0][0];
  const [name, tags, story, good, tip] = concept.types[type];
  return {
    type,
    name,
    tags,
    story,
    bars: count.map(([axis, n]) => [label(axis), percent(n), n === count[0][1]]),
    more: [['좋은 점', good], ['이렇게 하면 더 좋아요', tip], ...(type === concept.even ? [] : tie)],
  };
}

// ---------- 화면 ----------
export function playPage(app, [id, conceptId, gender] = []) {
  const play = PLAYS.find(p => p.id === id);
  if (!play) {
    app.innerHTML = `${head('Love tests', '다양한 테스트', link('#home', '광장'))}${lovetestShelf()}<h3 class="tests-more">나를 알아보는 테스트</h3>${testTiles()}`;
    fillShelf(app, 'play');
    return;
  }
  const concept = play.concepts.find(c => c.id === conceptId);
  if (!concept) {
    pickConcept(app, play);
    return;
  }
  if (concept.stories && !Object.prototype.hasOwnProperty.call(concept.stories, gender ?? '')) {
    pickGender(app, play, concept);
    return;
  }
  const path = [play.id, concept.id, ...(concept.stories ? [gender] : [])].join('/');
  const questions = questionsOf(concept, gender);
  const done = recall(path, questions);
  if (done) showResult(app, play, concept, gender, path, questions, done);
  else run(app, play, concept, gender, path, questions);
}

const lastResult = (path, concept, gender) => {
  const done = recall(path, questionsOf(concept, gender));
  return done ? `<small class="play-last">지난 결과: ${esc(resultOf(concept, done).name)}</small>` : '';
};
const choiceCard = (href, art, title, sub, extra) =>
  `<a class="card play-choice" href="${href}">${picture(art, 'portrait role-emblem')}<div class="info"><strong>${esc(title)}</strong><small>${esc(sub)}</small>${extra}</div></a>`;

function pickConcept(app, play) {
  app.innerHTML = `${head('Love tests', play.title, link('#play', '다양한 테스트'))}
    <p class="muted">해 보고 싶은 이야기를 골라 주세요.</p>
    <div class="grid play-choices">${play.concepts
      .map(c => {
        const path = `${play.id}/${c.id}`;
        const n = c.questions?.length ?? c.stories.MALE.steps.length;
        const last = c.stories ? '' : lastResult(path, c);
        return choiceCard(`#play/${path}`, c.art, c.title, c.sub, `<small>${n}문항</small>${last}`);
      })
      .join('')}</div>`;
}

function pickGender(app, play, concept) {
  app.innerHTML = `${head('Love tests', concept.title, link(`#play/${play.id}`, play.title))}
    <p class="muted">누구의 이야기로 시작할까요? 고른 쪽에 따라 상대와 이야기가 달라져요.</p>
    <div class="grid play-choices">${Object.entries(concept.stories)
      .map(([gender, story]) => {
        const path = `${play.id}/${concept.id}/${gender}`;
        return choiceCard(`#play/${path}`, story.partner[1], `${GENDER[gender]}로 시작하기`, `상대: ${story.partner[0]}`, lastResult(path, concept, gender));
      })
      .join('')}</div>`;
}

const upLink = (play, concept) => (concept.stories ? link(`#play/${play.id}/${concept.id}`, '남녀 다시 고르기') : link(`#play/${play.id}`, play.title));

/** 이야기 한 줄. 따옴표로 시작하면 상대의 말이다. */
const line = text => `<p class="${/^“/.test(text) ? 'play-speech' : 'play-scene-line'}">${esc(text)}</p>`;
/** 카톡 말풍선. *로 시작하면 상황 설명이고, 내가 고른 말에 따옴표가 있으면 따옴표 안만 보낸 말로 보여 준다. */
const bubble = (text, mine = false) => {
  if (text.startsWith('*')) return `<p class="chat-note">${esc(text.slice(1))}</p>`;
  const said = mine ? /“(.+?)”/.exec(text)?.[1] ?? text : text;
  return `<p class="chat-bubble${mine ? ' mine' : ''}">${esc(said)}</p>`;
};
const plain = text => text.replace(/^\*/, '');

function run(app, play, concept, gender, path, pool) {
  const draft = quizDraft(`play.${path}`, pool);
  const { questions, answers } = draft;
  const story = concept.stories?.[gender];
  let step = draft.step;
  let after = false; // 이야기에서 답을 고른 뒤 이어지는 장면을 보는 중
  app.innerHTML = `<div class="narrow">${head('Love tests', concept.title, upLink(play, concept))}<div id="play"></div></div>`;
  const root = app.querySelector('#play');

  const finish = () => {
    const done = questions.map(q => answers[q.id]);
    remember(path, done);
    draft.clear();
    showResult(app, play, concept, gender, path, questions, done);
    scrollTo(0, 0);
  };
  const forward = () => {
    after = false;
    if (step === questions.length - 1) {
      finish();
      return;
    }
    step += 1;
    render();
  };
  const partner = () => `<div class="play-partner">${picture(story.partner[1], 'role-emblem')}<strong>${esc(story.partner[0])}</strong></div>`;
  const chatLog = q =>
    questions
      .slice(0, step + 1)
      .map(x => {
        const chosen = x !== q || after ? x.options[answers[x.id]] : null;
        return `<p class="chat-time">${esc(x.scene)}</p>${x.lines.map(t => bubble(t)).join('')}${chosen ? bubble(chosen.label, true) + bubble(chosen.after) : ''}`;
      })
      .join('');

  const render = () => {
    draft.save(step);
    const q = questions[step];
    const picked = q.options[answers[q.id]];
    const last = step === questions.length - 1;
    const scene = !story
      ? ''
      : concept.chat
        ? `${partner()}<div class="chat-log" tabindex="0" aria-label="${esc(story.partner[0])} 님과의 대화">${chatLog(q)}</div>`
        : `${partner()}<div class="play-scene"><small>${esc(q.scene)}</small>${step === 0 && !after ? line(story.intro) : ''}${
            after ? `<p class="play-mine">${esc(picked.label)}</p>${line(picked.after)}` : q.lines.map(line).join('')
          }</div>`;
    const ask = after
      ? ''
      : `<h2>${esc(q.body)}</h2><div class="answer-list">${q.order
          .map(i => `<button type="button" data-choice="${i}" aria-pressed="${answers[q.id] === i}">${esc(plain(q.options[i].label))}</button>`)
          .join('')}</div>`;
    root.innerHTML = `<div class="box question ${questionMotion(root, step)}"><small>${step + 1} / ${questions.length}</small>
        <progress value="${step + 1}" max="${questions.length}"></progress>${
          concept.chat && step === 0 && !after ? `<p class="muted">${esc(story.intro)}</p>` : ''
        }${scene}${ask}</div>
      <div class="flex test-nav"><button type="button" id="prev">${after ? '다시 고르기' : '뒤로가기'}</button><button type="button" id="next" class="primary" ${
        picked || after ? '' : 'disabled'
      }>${last && (after || !story) ? '결과 보기' : '다음'}</button></div>`;
    const log = root.querySelector('.chat-log');
    if (log) log.scrollTop = log.scrollHeight;
    root.querySelectorAll('[data-choice]').forEach(b => {
      b.onclick = () => {
        answers[q.id] = Number(b.dataset.choice);
        if (story) after = true;
        else if (!last) step += 1;
        render();
      };
    });
    root.querySelector('#prev').onclick = () => {
      if (after) after = false;
      else if (step === 0) {
        location.hash = upHash(play, concept);
        return;
      } else step -= 1;
      render();
    };
    root.querySelector('#next').onclick = () => {
      if (story && !after) {
        after = true;
        render();
      } else forward();
    };
    if (after) root.querySelector('#next').focus({ preventScroll: true });
  };
  render();
}
const upHash = (play, concept) => `play/${play.id}${concept.stories ? `/${concept.id}` : ''}`;

function showResult(app, play, concept, gender, path, questions, answers) {
  const r = resultOf(concept, answers);
  const story = concept.stories?.[gender];
  app.innerHTML = `<div class="narrow">${head('Love tests', '테스트 결과', upLink(play, concept))}
    <article class="box character-detail"><div class="eyebrow">${esc(play.title)} · ${esc(concept.title)}</div>${picture(story?.partner[1] ?? concept.art, 'role-emblem')}
      <div class="tags">${esc(r.tags)}</div><h2>${esc(r.name)}</h2><p>${esc(r.story)}</p>
      ${story ? `<h3>${esc(story.partner[0])} 님의 한마디</h3><p>${esc(concept.ending[r.type])}</p>` : ''}
      ${r.more.map(([title, text]) => `<h3>${esc(title)}</h3><p>${esc(text)}</p>`).join('')}</article>
    <section class="box"><h3>나의 답</h3>${r.bars.map(b => bar(...b)).join('')}<p class="muted">${esc(concept.note)}</p></section>
    <div class="flex"><button type="button" id="again">다시 하기</button><a class="btn" href="#play/${play.id}">다른 이야기 고르기</a><a class="btn primary" href="#play">다른 테스트 하기</a></div>
    <p class="muted">재미로 보는 결과예요. 이 브라우저에만 저장되고 추천이나 매칭에는 쓰지 않아요.</p></div>`;
  app.querySelector('#again').onclick = () => {
    run(app, play, concept, gender, path, questions);
    scrollTo(0, 0);
  };
}
