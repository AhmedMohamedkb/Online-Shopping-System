// Comparison test (Phase IV: experiments with 5 users, results with ANOVA). Every participant does the same three tasks
// twice: with the hand and with the control object. The facilitator uses the keyboard:
//   C  start (asks for the participant code, P01 ...) / stop        N  start the next task        F  the task failed
// Only the technique being tested works; the other one is locked. Products keep one fixed order and suggestions are off.
// Results go to experiment_logger.py: 04_data/experiments/comparison.csv and ratings.csv. Then 6_ANOVA_RESULTS.bat.
const TECHNIQUES = {  // technique: [what to use, how it works]
  hand: ['your empty HAND', 'Point = highlight, pinch = select, fist = back.'],  // the first technique
  object: ['the GREEN OBJECT', 'Up = next, down = previous, right = select, left = back.'],  // the second technique
};
// Who starts with what: odd numbers start with the hand, even numbers with the object.
const CMP_ORDERS = [['hand', 'object'], ['object', 'hand']];  // the two possible orders
// Different products, but always 1 and 3 steps away from the first one, so no technique gets an easier pair.
const CMP_PAIRS = [['laptop', 'charger'], ['tablet', 'watch'], ['laptop', 'watch']];  // [first product, second product] for each round
const CMP_LIMIT = 90;  // seconds; a failed task counts as this long
const CMP_QUESTIONS = [['satisfaction', 'I was satisfied with using the store this way.'],  // the three rating questions
  // the other two questions
  ['engagement', 'Using the store this way was engaging.'], ['usability', 'The store was easy to use this way.']];
const cmp = { asking: null, pid: null, session: null, block: 0, next: 0, task: null, order: [], rating: null, finished: false, note: '' };  // test state: participant, session, technique number, task number, ...

const cmpNow = () => cmp.order[cmp.block];  // the technique being tested now
const cmpPair = () => CMP_PAIRS[(cmp.number + cmp.block) % 3];  // the two products for this technique
// Whether this technique ('hand' or 'object') must not work right now.
const cmpBlocks = (technique) => !!cmp.pid && (cmp.rating ? technique !== 'hand' : cmp.finished || cmpNow() !== technique);  // the ratings are always given with the hand

function cmpTasks() {  // the three tasks for the current technique
  const [a, b] = cmpPair();  // the two products of this part
  const open = (id) => state.route === 'product' && state.params.id === id;  // is this product's page open?
  return [  // each task: name, what to say, where it starts, when it is done, which pages are on the right path
    // starts on Home
    { name: 'C1 Open a product', say: `Open the ${product(a).name}.`, from: () => go('home'), done: () => open(a),
      right: (r, id) => r === 'home' || (r === 'product' && id === a) },  // the pages that are allowed
    // starts on the page of the first product
    { name: 'C2 Go back, open another', say: `Go back, then open the ${product(b).name}.`, from: () => { go('home'); go('product', { id: a }); }, done: () => open(b),
      right: (r, id) => r === 'home' || (r === 'product' && id === b) },  // the pages that are allowed
    // starts on the page of the product
    { name: 'C3 Add to cart and order', say: `Add the ${product(b).name} to the cart and place the order.`, from: () => { go('home'); go('product', { id: b }); }, done: () => state.route === 'success',
      // the pages that are allowed
      right: (r, id) => ['cart', 'confirmOrder', 'success'].includes(r) || (r === 'product' && id === b) },
  ];
}

// C asks for the participant number on the page itself. A browser dialog would stop the page, and the camera with it.
function cmpAsk() {
  // only one session at a time
  if (exp.pid) return toast('warning', 'warning', 'Comparison test', 'End the other session first (X).');
  cmp.asking = '';  // nothing typed yet
  cmpAskShow();  // show the card
}
function cmpAskShow() {  // draws the card for the number
  let el = document.querySelector('.cmp-ask');  // the card, if it is already there
  if (cmp.asking === null) return el && el.remove();  // not asking any more: remove it
  // make a new card if there is none
  el = el || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'cmp' }));
  el.classList.add('cmp-ask');  // its name in the style file
  // the title and the text
  el.innerHTML = `<div class="cmp-card"><h1>Comparison test</h1><p>Type the participant number: 1, 2, 3 ... (0 for a trial run). No names.</p>
    <div class="cmp-number">${cmp.asking || '&nbsp;'}</div><p>${state.camera === 'on' ? '' : '<b>The camera is not on yet.</b> '}Enter = start · Esc = cancel</p></div>`;
}
function cmpAskKey(e) {  // handles the keys while the number is typed
  if (/^[0-9]$/.test(e.key) && cmp.asking.length < 3) cmp.asking += e.key;  // add a digit, at most three
  else if (e.key === 'Backspace') cmp.asking = cmp.asking.slice(0, -1);  // remove the last digit
  else if (e.key === 'Escape') cmp.asking = null;  // stop asking
  // begin the test
  else if (e.key === 'Enter' && cmp.asking !== '') { const typed = cmp.asking; cmp.asking = null; cmpAskShow(); return cmpStart(typed); }
  cmpAskShow();  // draw the card again
}

function cmpStart(typed) {  // starts the test for the number typed
  const code = participantCode(typed);  // the code, for example P01
  if (!code) return;  // not a number
  if (!state.user) state.user = { userId: 'GUEST', name: 'Guest', device: 'comparison test' };  // sign in as a guest
  const number = Number(code.slice(1));  // the number without the P
  Object.assign(cmp, { pid: code, session: localTime(), number, order: CMP_ORDERS[(number + 1) % 2], block: 0, next: 0, task: null, rating: null, finished: false, note: '' });  // odd participant numbers start with the hand
  document.body.dataset.theme = 'neutral';  // the same style for everybody
  // tell the logger that it started
  expSend({ type: 'cmp_start', participant: code, session: cmp.session, order: cmp.order.join(' ') });
  cmpReset(() => go('home'));  // empty the store and go to Home
  cmpPanel();  // show the panel
}

function cmpStop() {  // C again: stop the test
  // ask before the test is stopped
  if (!cmp.finished && !confirm('Stop the comparison test? This participant is not complete and will not count.')) return;
  // tell the logger that it ended
  expSend({ type: 'cmp_end', participant: cmp.pid, session: cmp.session, complete: cmp.finished });
  cmp.pid = null; cmp.task = cmp.rating = null;  // nothing is running any more
  applyTheme();  // back to the user's style
  document.querySelector('.cmp')?.remove();  // close the rating card if open
  cmpReset(() => go('home'));  // empty the store and go to Home
  cmpPanel();  // remove the panel
}

function cmpReset(where) { state.cart = {}; state.history = []; cmp.setting = true; where(); cmp.setting = false; }  // empty cart and history, then go to the start page (not counted as wrong)

function cmpNext() {  // N: start the next task
  if (cmp.task || cmp.rating || cmp.finished) return;  // not possible right now
  const task = cmpTasks()[cmp.next];  // the next task
  cmpReset(task.from);  // go to the task's start page
  cmp.task = { ...task, start: performance.now(), seconds: 0, wrong: 0, actions: 0, unrecognized: 0 };  // timer and counters
  cmpPanel();  // show it in the panel
}

function cmpFinish(result) {  // ends the running task and sends the result
  const t = cmp.task;  // the running task
  if (!t) return;  // no task is running
  cmp.task = null;  // it is over now
  const seconds = result === 'success' ? Math.round((performance.now() - t.start) / 100) / 10 : CMP_LIMIT;  // a failed task counts as the limit
  // send the result to the logger
  expSend({ type: 'cmp_task', participant: cmp.pid, session: cmp.session, technique: cmpNow(), block: cmp.block + 1,
    // the task, the time and the mistakes
    task_no: (cmp.block + 1) * 10 + cmp.next + 1, task: t.name, result, seconds, wrong: t.wrong, actions: t.actions,
    unrecognized: t.unrecognized, ended_at: localTime() });  // the gestures that were not understood, and the time
  cmp.note = `${result === 'success' ? `Done in ${seconds} s.` : `Marked as ${result}.`}`;  // the text for the panel
  cmp.next += 1;  // go to the next task
  if (cmp.next >= cmpTasks().length) cmpRate();  // all three tasks done: ask the questions
  cmpPanel();  // show the panel
}

// Called on every page change: leaving the right path is a wrong action. The same rule for both techniques.
function cmpRoute() {
  const t = cmp.task;  // the running task
  if (!t || cmp.setting) return;  // no task, or the page is just being prepared
  const here = `${state.route}:${state.params.id || ''}`;  // the current page
  if (here === t.last) return;  // same page as before
  t.last = here;  // remember this page
  if (!t.right(state.route, state.params.id)) t.wrong += 1;  // not on the right path
}
function cmpAction(name) {  // counts every action during a task
  if (!cmp.task) return;  // no task is running
  cmp.task.actions += 1;  // one more action
  if (name === 'unrecognized') cmp.task.unrecognized += 1;  // one more that was not understood
}

// After each technique the participant answers three questions with the hand: point at a number and pinch. Another
// pinch in the same row changes the answer. The hand works here for both techniques.
function cmpRate() {
  cmp.rating = {};  // no answers yet
  document.body.appendChild(Object.assign(document.createElement('div'), { className: 'overlay cmp' }));  // the rating card
  cmpRateShow();  // show the questions
}
function cmpRateShow() {  // draws the card with the answers chosen so far
  const el = document.querySelector('.cmp');  // the card
  if (!el) return;  // it is not open
  // the button that was highlighted, and if all are answered
  const keep = focused && focused.dataset.action, done = CMP_QUESTIONS.every(([key]) => key in cmp.rating);
  // the title and the text
  el.innerHTML = `<div class="cmp-card"><h1>How was ${TECHNIQUES[cmpNow()][0]}?</h1><p>Point at a number with your hand and pinch. 1 = not at all, 7 = very much.</p>
    ${CMP_QUESTIONS.map(([key, text]) => `<div class="cmp-q${key in cmp.rating ? ' answered' : ''}"><b>${text}</b><span>${[1, 2, 3, 4, 5, 6, 7].map((n) => `<button data-focus data-action="cmp-rate:${key}:${n}" data-label="${n}"${cmp.rating[key] === n ? ' class="on"' : ''}>${n}</button>`).join('')}</span></div>`).join('')}
    ${done ? '<button class="cmp-go" data-focus data-action="cmp-rated" data-label="Continue">Continue</button>' : '<p class="cmp-wait">Answer all three to continue.</p>'}</div>`;
  if (keep) { const again = el.querySelector(`[data-action="${keep}"]`); if (again) setFocus(again); }  // keep the highlight where the hand is
}
function cmpRateAnswer(key, n) {  // called when a number is pinched
  if (!cmp.rating) return;  // no questions are shown
  cmp.rating[key] = Number(n);  // remember the answer
  cmpRateShow();  // show it
}
function cmpRated() {  // sends the ratings and moves to the next technique
  const el = document.querySelector('.cmp');  // the card
  if (!cmp.rating || Object.keys(cmp.rating).length < CMP_QUESTIONS.length) return;  // not everything is answered
  // send the answers to the logger
  expSend({ type: 'cmp_rating', participant: cmp.pid, session: cmp.session, technique: cmpNow(), task_no: (cmp.block + 1) * 10 + 9, ...cmp.rating, ended_at: localTime() });
  el.remove(); focused = null;  // close the card
  cmp.rating = null; cmp.next = 0; cmp.note = '';  // start again with the first task
  if (cmp.block + 1 < cmp.order.length) cmp.block += 1; else cmp.finished = true;  // next technique, or finished
  cmpReset(() => go('home'));  // empty the store and go to Home
  cmpPanel();  // show the panel
}

function cmpPanel() {  // draws the panel for the person running the test
  let el = document.querySelector('.exp-panel.cmp-panel');  // the panel, if it is already there
  if (!cmp.pid) return el && el.remove();  // no test is running: remove it
  // make a new panel if there is none
  el = el || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'exp-panel cmp-panel' }));
  const t = cmp.task, [what, how] = TECHNIQUES[cmpNow()];  // the running task, and the text of the technique
  const waiting = cmpNow() === 'object' ? (state.control ? '<span class="exp-ok">object seen</span>' : '<span class="exp-bad">hold up the object</span>') : '';  // is the control object in view?
  let text;  // the text of the panel
  if (cmp.finished) text = '<b>Finished, thank you!</b> Press C to end the session.';  // everything is done
  // the questions are shown
  else if (cmp.rating) text = 'The participant answers with the hand: point at a number and pinch.';
  else if (t) text = `<b>${t.say}</b> <span class="exp-time">${Math.floor(t.seconds)} s</span>`;  // a task is running
  // a new part begins
  else if (cmp.next === 0) text = `Part ${cmp.block + 1} of ${cmp.order.length}: use <b>${what}</b>. ${how} Practise for a minute. Then read aloud: “${cmpTasks()[0].say}” and <b>press N</b>`;
  else text = `${cmp.note} Read aloud: “${cmpTasks()[cmp.next].say}” and <b>press N</b>`;  // the next task can start
  // is everything saved
  const saved = exp.queue.length ? `<span class="exp-bad">${exp.queue.length} not saved yet</span>` : '<span class="exp-ok">saved</span>';
  // fill the panel
  el.innerHTML = `<span class="exp-id">${cmp.pid}</span><span>${text}</span><span class="exp-keys">${waiting} ${saved} · N start · F failed · C stop</span>`;
}

// While the test runs, the keyboard belongs to the person running it: nothing on it may help with a task.
function cmpKey(e) {  // returns true if the key was used (or blocked)
  const k = keyLetter(e);  // the letter of the key
  if (e.ctrlKey || e.altKey || e.metaKey || /^f\d/.test(k)) return false;  // let browser shortcuts and F-keys through
  if (cmp.asking !== null) { cmpAskKey(e); return true; }  // typing the participant number
  if (k === 'c') { cmp.pid ? cmpStop() : cmpAsk(); return true; }  // start or stop
  if (!cmp.pid) return false;  // no test is running
  if (cmp.rating) return true;  // the participant answers with the hand
  if (k === 'n') cmpNext(); else if (k === 'f') cmpFinish('failed');  // N next task, F failed
  return true;  // every other key is swallowed during the test
}

setInterval(() => {  // 10 times a second: update the timer and check the task
  if (!cmp.pid) return;  // no test is running
  const t = cmp.task;  // the running task
  if (t) {  // there is one
    t.seconds = (performance.now() - t.start) / 1000;  // how long it has been running
    if (t.done()) return cmpFinish('success');  // the task is done
    if (t.seconds > CMP_LIMIT) return cmpFinish('timeout');  // it took too long
  }
  cmpPanel();  // show the new time
}, 100);  // every 100 milliseconds
