// Comparison test (experiments with 5 users, results with ANOVA). Every participant does the same three tasks
// three times: with the hand, with the control object and with the mouse. The person running the test uses the keyboard:
//   C  start (asks for the participant code, P01 ...) / stop        N  start the next task        F  the task failed
// Only the technique being tested works; the others are locked. Products keep one fixed order and suggestions are off.
// Results go to experiment_logger.py: 04_data/experiments/comparison.csv and ratings.csv. Then 6_ANOVA_RESULTS.bat.
const TECHNIQUES = {  // technique: [what to use, how it works]
  hand: ['your empty HAND', 'Point = highlight, pinch = select, fist = back.'],
  object: ['the GREEN OBJECT', 'Up = next, down = previous, right = select, left = back.'],
  mouse: ['the MOUSE', 'Move and click as usual.'],
};
// Who starts with what: over any 3 participants in a row each technique is first, second and third once.
const CMP_ORDERS = [['hand', 'object', 'mouse'], ['object', 'mouse', 'hand'], ['mouse', 'hand', 'object'],
  ['hand', 'mouse', 'object'], ['object', 'hand', 'mouse'], ['mouse', 'object', 'hand']];
// Different products, but always 1 and 3 steps away from the first one, so no technique gets an easier pair.
// (Not the Mouse: "open the Mouse" is confusing while the mouse is being tested.)
const CMP_PAIRS = [['laptop', 'headphones'], ['cable', 'watch'], ['laptop', 'watch']];
const CMP_LIMIT = 90;  // seconds; a failed task counts as this long
const CMP_QUESTIONS = [['satisfaction', 'I was satisfied with using the store this way.'],  // the three rating questions
  ['engagement', 'Using the store this way was engaging.'], ['usability', 'The store was easy to use this way.']];
const cmp = { pid: null, session: null, block: 0, next: 0, task: null, order: [], rating: null, finished: false, note: '' };  // test state: participant, session, technique number, task number, ...

const cmpNow = () => cmp.order[cmp.block];  // the technique being tested now
const cmpPair = () => CMP_PAIRS[(cmp.number + cmp.block) % 3];  // the two products for this technique
// Whether this technique ('hand', 'object' or 'mouse') must not work right now.
const cmpBlocks = (technique) => !!cmp.pid && (!!cmp.rating || cmp.finished || cmpNow() !== technique);

function cmpTasks() {  // the three tasks for the current technique
  const [a, b] = cmpPair();
  const open = (id) => state.route === 'product' && state.params.id === id;  // is this product's page open?
  return [  // each task: name, what to say, where it starts, when it is done, which pages are on the right path
    { name: 'C1 Open a product', say: `Open the ${product(a).name}.`, from: () => go('home'), done: () => open(a),
      right: (r, id) => r === 'home' || (r === 'product' && id === a) },
    { name: 'C2 Go back, open another', say: `Go back, then open the ${product(b).name}.`, from: () => { go('home'); go('product', { id: a }); }, done: () => open(b),
      right: (r, id) => r === 'home' || (r === 'product' && id === b) },
    { name: 'C3 Add to cart and order', say: `Add the ${product(b).name} to the cart and place the order.`, from: () => { go('home'); go('product', { id: b }); }, done: () => state.route === 'success',
      right: (r, id) => ['cart', 'confirmOrder', 'success'].includes(r) || (r === 'product' && id === b) },
  ];
}

function cmpStart() {  // C: start the test
  if (exp.pid) return alert('End the other session first (X).');
  const typed = prompt('COMPARISON TEST\nParticipant number (1, 2, 3 ...; 0 for a trial run). No names.'), code = participantCode(typed);
  if (!code) { if (typed) alert('Type a number, never a name.'); return; }
  if (state.camera !== 'on' && !confirm('The camera is not on yet, and two of the three techniques need it. Start anyway?')) return;
  if (!state.user) state.user = { userId: 'GUEST', name: 'Guest', device: 'comparison test' };  // sign in as a guest
  const number = Number(code.slice(1));
  Object.assign(cmp, { pid: code, session: localTime(), number, order: CMP_ORDERS[(number - 1 + 6) % 6], block: 0, next: 0, task: null, rating: null, finished: false, note: '' });  // order depends on the participant number
  document.body.dataset.theme = 'neutral';  // the same style for everybody
  expSend({ type: 'cmp_start', participant: code, session: cmp.session, order: cmp.order.join(' ') });
  cmpReset(() => go('home'));
  cmpPanel();
}

function cmpStop() {  // C again: stop the test
  if (!cmp.finished && !confirm('Stop the comparison test? This participant is not complete and will not count.')) return;
  expSend({ type: 'cmp_end', participant: cmp.pid, session: cmp.session, complete: cmp.finished });
  cmp.pid = null; cmp.task = cmp.rating = null;
  applyTheme();  // back to the user's style
  document.querySelector('.cmp')?.remove();  // close the rating card if open
  cmpReset(() => go('home'));
  cmpPanel();
}

function cmpReset(where) { state.cart = {}; state.history = []; cmp.setting = true; where(); cmp.setting = false; }  // empty cart and history, then go to the start page (not counted as wrong)

function cmpNext() {  // N: start the next task
  if (cmp.task || cmp.rating || cmp.finished) return;
  const task = cmpTasks()[cmp.next];
  cmpReset(task.from);  // go to the task's start page
  cmp.task = { ...task, start: performance.now(), seconds: 0, wrong: 0, actions: 0, unrecognized: 0 };  // timer and counters
  cmpPanel();
}

function cmpFinish(result) {  // ends the running task and sends the result
  const t = cmp.task;
  if (!t) return;
  cmp.task = null;
  const seconds = result === 'success' ? Math.round((performance.now() - t.start) / 100) / 10 : CMP_LIMIT;  // a failed task counts as the limit
  expSend({ type: 'cmp_task', participant: cmp.pid, session: cmp.session, technique: cmpNow(), block: cmp.block + 1,
    task_no: (cmp.block + 1) * 10 + cmp.next + 1, task: t.name, result, seconds, wrong: t.wrong, actions: t.actions,
    unrecognized: t.unrecognized, ended_at: localTime() });
  cmp.note = `${result === 'success' ? `Done in ${seconds} s.` : `Marked as ${result}.`}`;
  cmp.next += 1;
  if (cmp.next >= cmpTasks().length) cmpRate();  // all three tasks done: ask the questions
  cmpPanel();
}

// Called on every page change: leaving the right path is a wrong action. The same rule for all three techniques.
function cmpRoute() {
  const t = cmp.task;
  if (!t || cmp.setting) return;
  const here = `${state.route}:${state.params.id || ''}`;  // the current page
  if (here === t.last) return;  // same page as before
  t.last = here;
  if (!t.right(state.route, state.params.id)) t.wrong += 1;  // not on the right path
}
function cmpAction(name) {  // counts every action during a task
  if (!cmp.task) return;
  cmp.task.actions += 1;
  if (name === 'unrecognized') cmp.task.unrecognized += 1;
}

// After each technique the participant answers three questions with the mouse.
function cmpRate() {
  cmp.rating = {};
  const el = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'cmp' }));  // the rating card
  el.innerHTML = `<div class="cmp-card"><h1>How was ${TECHNIQUES[cmpNow()][0]}?</h1><p>Use the mouse. 1 = not at all, 7 = very much.</p>
    ${CMP_QUESTIONS.map(([key, text]) => `<div class="cmp-q" data-key="${key}"><b>${text}</b><span>${[1, 2, 3, 4, 5, 6, 7].map((n) => `<button data-n="${n}">${n}</button>`).join('')}</span></div>`).join('')}
    <button class="cmp-go" disabled>Continue</button></div>`;
  el.addEventListener('click', (e) => {  // a click on the card
    const b = e.target.closest('button');
    if (!b) return;
    if (b.classList.contains('cmp-go')) return cmpRated(el);  // Continue
    const q = b.closest('.cmp-q');
    q.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));  // mark the chosen number
    cmp.rating[q.dataset.key] = Number(b.dataset.n);
    el.querySelector('.cmp-go').disabled = Object.keys(cmp.rating).length < CMP_QUESTIONS.length;  // Continue only when all are answered
  });
}
function cmpRated(el) {  // sends the ratings and moves to the next technique
  if (Object.keys(cmp.rating).length < CMP_QUESTIONS.length) return;
  expSend({ type: 'cmp_rating', participant: cmp.pid, session: cmp.session, technique: cmpNow(), task_no: (cmp.block + 1) * 10 + 9, ...cmp.rating, ended_at: localTime() });
  el.remove();
  cmp.rating = null; cmp.next = 0; cmp.note = '';
  if (cmp.block + 1 < cmp.order.length) cmp.block += 1; else cmp.finished = true;  // next technique, or finished
  cmpReset(() => go('home'));
  cmpPanel();
}

function cmpPanel() {  // draws the panel for the person running the test
  let el = document.querySelector('.exp-panel.cmp-panel');
  if (!cmp.pid) return el && el.remove();
  el = el || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'exp-panel cmp-panel' }));
  const t = cmp.task, [what, how] = TECHNIQUES[cmpNow()];
  const waiting = cmpNow() === 'object' ? (state.control ? '<span class="exp-ok">object seen</span>' : '<span class="exp-bad">hold up the object</span>') : '';  // is the control object in view?
  let text;
  if (cmp.finished) text = '<b>Finished, thank you!</b> Press C to end the session.';
  else if (cmp.rating) text = 'The participant answers the three questions.';
  else if (t) text = `<b>${t.say}</b> <span class="exp-time">${Math.floor(t.seconds)} s</span>`;
  else if (cmp.next === 0) text = `Part ${cmp.block + 1} of 3: use <b>${what}</b>. ${how} Practise for a minute. Then read aloud: “${cmpTasks()[0].say}” and <b>press N</b>`;
  else text = `${cmp.note} Read aloud: “${cmpTasks()[cmp.next].say}” and <b>press N</b>`;
  const saved = exp.queue.length ? `<span class="exp-bad">${exp.queue.length} not saved yet</span>` : '<span class="exp-ok">saved</span>';
  el.innerHTML = `<span class="exp-id">${cmp.pid}</span><span>${text}</span><span class="exp-keys">${waiting} ${saved} · N start · F failed · C stop</span>`;
}

// While the test runs, the keyboard belongs to the person running it: nothing on it may help with a task.
function cmpKey(e) {  // returns true if the key was used (or blocked)
  const k = keyLetter(e);
  if (e.ctrlKey || e.altKey || e.metaKey || /^f\d/.test(k)) return false;  // let browser shortcuts and F-keys through
  if (k === 'c') { cmp.pid ? cmpStop() : cmpStart(); return true; }
  if (!cmp.pid) return false;
  if (k === 'n') cmpNext(); else if (k === 'f') cmpFinish('failed');
  return true;  // every other key is swallowed during the test
}
for (const kind of ['click', 'mouseover', 'pointerdown', 'wheel']) {  // lock the mouse when it is not the technique being tested
  window.addEventListener(kind, (e) => {
    if (kind === 'click' && cmp.task && !cmpBlocks('mouse')) cmpAction('click');  // count mouse clicks in the mouse part
    if (cmpBlocks('mouse') && !(e.target.closest && e.target.closest('.cmp'))) { e.stopImmediatePropagation(); e.preventDefault(); }  // block it (except on the rating card)
  }, { capture: true, passive: false });
}

setInterval(() => {  // 10 times a second: update the timer and check the task
  if (!cmp.pid) return;
  const t = cmp.task;
  if (t) {
    t.seconds = (performance.now() - t.start) / 1000;
    if (t.done()) return cmpFinish('success');
    if (t.seconds > CMP_LIMIT) return cmpFinish('timeout');
  }
  cmpPanel();
}, 100);
