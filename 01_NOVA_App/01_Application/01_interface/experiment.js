// Experiment mode (record experiments with users). The person running the test drives it from the keyboard:
//   X  start a session (asks for the participant code, P01 ... P10) / end it
//   N  start the next task      F  mark the running task failed      K  skip it
// A task ends by itself when NOVA sees it done, or after 3 minutes. Each result goes to the experiment logger
// (experiment_logger.py), which saves it in 04_data/experiments/results.csv and answers exp_saved. Until it answers,
// the row is kept in this browser and sent again.
// the row is kept in this browser and sent again. Protocol: 03_Documentation/07_Experiments/Experiment_Protocol.md.
const EXP_TASKS = [  // [name in the results, what the participant is asked, function that says if it is done]
  ['T1 Sign in', 'Choose a style, then sign in with the lab phone.', () => !!state.user],  // done when somebody is signed in
  // done when the page of the headphones is open
  ['T2 Open the headphones', 'Find the Headphones and open them.', () => state.route === 'product' && state.params.id === 'headphones'],
  // done when a model is being turned
  ['T3 Turn the 3D model', 'Turn the 3D Headphones around with your hand.', () => !!state.rotating],
  // done when the headphones are in the cart
  ['T4 Add to cart', 'Add the Headphones to your cart.', () => (state.cart.headphones || 0) > 0],
  // done when the camera has found a product
  ['T5 Find with the camera', 'Open the camera and show it a real product.', () => state.route === 'camera' && !!(state.scan && state.scan.cat)],
  // done when the watch was on the wrist for 2 seconds
  ['T6 Try on the watch', 'Try on the Smart Watch on your wrist.', () => exp.posedFor >= 2],
  ['T7 Place the order', 'Place your order.', () => state.route === 'success'],  // done when the order page is shown
  ['T8 Edit your history', 'Remove one product from your history.', () => exp.forgot],  // done when a product was removed
  ['T9 Eye tracking', 'Turn on eye tracking and follow the dots.', () => !!state.gazeOn],  // done when eye tracking is on
];
const EXP_LIMIT = 180;  // seconds before a task counts as timed out
const localTime = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 19);  // date and time as on the wall clock
const exp = { pid: null, session: null, i: -1, task: null, posedFor: 0, forgot: false, queue: [], note: '' };  // the session state: participant, session id, task number, running task, ...

function expPanel() {  // draws the small panel that shows the running task
  let el = document.querySelector('.exp-panel');  // the panel, if it is already there
  if (!exp.pid) return el && el.remove();  // no session: remove the panel
  el = el || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'exp-panel' }));  // create it if missing
  const t = exp.task, n = EXP_TASKS.length;  // the running task and the number of tasks
  const left = t ? `Task ${exp.i + 1} of ${n}: <b>${EXP_TASKS[exp.i][1]}</b> <span class="exp-time">${Math.floor(t.seconds / 60)}:${String(Math.floor(t.seconds % 60)).padStart(2, '0')}</span>`  // running task and its time m:ss
    // what to do next
    : exp.i + 1 < n ? `${exp.note} <b>Press N</b> for task ${exp.i + 2} of ${n}` : `${exp.note} <b>All tasks done.</b> Press X to end, then hand over the questionnaire.`;
  const saved = exp.queue.length ? `<span class="exp-bad">${exp.queue.length} not saved yet</span>` : '<span class="exp-ok">saved</span>';  // save status
  // fill the panel
  el.innerHTML = `<span class="exp-id">${exp.pid}</span><span>${left}</span><span class="exp-keys">${saved} · N next · F failed · K skip · X end</span>`;
}

function expStart() {  // X: start a session
  const typed = prompt('Participant number (1, 2, 3 …). No names.'), code = participantCode(typed);  // ask for the number
  if (!code) { if (typed) alert('Type a number, never a name.'); return; }  // refuse names
  // remember the new session
  Object.assign(exp, { pid: code, session: localTime(), i: -1, task: null, note: 'Session started.' });
  // tell the logger that it started
  expSend({ type: 'exp_start', participant: code, session: exp.session, route: state.route, signed_in: !!state.user });
  // the last person is still signed in
  if (state.user) toast('warning', 'warning', 'Someone is already signed in', 'Restart NOVA before each participant, so task 1 starts signed out.', 8000);
  expPanel();  // show the panel
}

function expEnd() {  // X again: end the session
  // ask before a task is stopped
  if (exp.task && !confirm(`Task ${exp.i + 1} is still running. End the session anyway? It is saved as failed.`)) return;
  if (exp.task) expFinish('failed');  // save the task that was running
  // tell the logger that it ended
  expSend({ type: 'exp_end', participant: exp.pid, session: exp.session, tasks_done: exp.i + 1 });
  // The lab phone's account is shared: clear its history so the next participant starts the same way.
  if (state.user && state.user.userId !== 'GUEST') tellActivity('forget_all', []);
  // say what to do next
  toast('neutral', 'check', `Session ${exp.pid} ended`, 'Restart NOVA before the next participant.', 8000);
  exp.pid = null;  // no session any more
  expPanel();  // remove the panel
}

function expNext() {  // N: start the next task
  if (exp.task || exp.i + 1 >= EXP_TASKS.length) return;  // a task is running, or none left
  const [name, , done] = EXP_TASKS[exp.i + 1];  // the name of the task, and how to see that it is done
  exp.posedFor = 0; exp.forgot = false;  // reset the task helpers
  if (done()) { exp.note = `${name} is already done on this screen: set it up again, then`; return expPanel(); }  // it would finish at once
  exp.i += 1;  // go to the next task
  exp.task = { start: performance.now(), seconds: 0, gestures: 0, pinches: 0, pinchNothing: 0, fists: 0, swipes: 0, circles: 0, unrecognized: 0 };  // timer and gesture counters
  expPanel();  // show it in the panel
}

function expFinish(result) {  // ends the running task with a result and sends it
  const t = exp.task;  // the running task
  if (!t) return;  // no task is running
  exp.task = null;  // it is over now
  const seconds = Math.round((performance.now() - t.start) / 100) / 10;  // time, one decimal
  expSend({  // send the result to the logger
    // who, which task and the result
    type: 'exp_task', participant: exp.pid, session: exp.session, task_no: exp.i + 1, task: EXP_TASKS[exp.i][0], result, seconds,
    errors: t.unrecognized + t.pinchNothing, gestures: t.gestures, pinches: t.pinches, pinch_nothing: t.pinchNothing, fists: t.fists,  // errors = unrecognized gestures + pinches on nothing
    // the gestures, and how the person signed in
    swipes: t.swipes, circles: t.circles, unrecognized: t.unrecognized, signin: state.user ? state.user.device : '',
    gaze_error: state.gazeError ?? '', ended_at: localTime(),  // how good the eye tracking was, and the time
  });
  exp.note = `${EXP_TASKS[exp.i][0]}: ${result} in ${seconds} s.`;  // the text for the panel
  expPanel();  // show it
}

// Every message is kept (and in localStorage) until the logger says it is saved.
function expSend(msg) {
  msg.id = `${msg.participant}-${msg.session}-${msg.type}-${msg.task_no || 0}`;  // a unique id, so a resent message is not saved twice
  exp.queue.push({ msg, at: performance.now() });  // wait for its answer
  localStorage.setItem(`nova-exp-${msg.participant}`, JSON.stringify([...JSON.parse(localStorage.getItem(`nova-exp-${msg.participant}`) || '[]'), msg]));  // backup copy in the browser
  send(msg);  // to the hub
}
function expSaved(msg) {  // the logger answered
  exp.queue = exp.queue.filter((q) => q.msg.id !== msg.id);  // saved, or refused for good: no point sending it again
  // say that it was not saved
  if (!msg.ok) toast('warning', 'warning', 'Experiment result not saved', plain(msg.error || ''), 8000);
  expPanel();  // show the new number
}
setInterval(() => {  // the logger was not running, or the hub restarted: send what is still waiting for an answer
  exp.queue.forEach((q) => { if (performance.now() - q.at > 3000) { q.at = performance.now(); send(q.msg); } });  // resend after 3 s without an answer
  if (exp.pid) expPanel();  // draw the panel again
}, 2000);  // every 2 seconds

function expGesture(msg) {  // counts each gesture during a task
  const t = exp.task;  // the running task
  if (!t) return;  // no task is running
  t.gestures += 1;  // one more gesture
  if (msg.name === 'pinch') { t.pinches += 1; if (!focused) t.pinchNothing += 1; }  // a pinch with nothing highlighted is an error
  else if (msg.name === 'fist') t.fists += 1;  // one more fist
  else if (msg.name.startsWith('swipe')) t.swipes += 1;  // one more swipe
  else if (msg.name === 'circle') t.circles += 1;  // one more circle
  else if (msg.name === 'unrecognized') t.unrecognized += 1;  // one more that was not understood
}

// The letter printed on the key in English, whatever the keyboard language is (on an Arabic keyboard C types another letter).
const keyLetter = (e) => (/^Key[A-Z]$/.test(e.code || '') ? e.code[3].toLowerCase() : e.key.toLowerCase());
// "P01", "1" or Arabic digits -> "P01"; anything without a number (a name) -> ''.
function participantCode(text) {
  const n = (text || '').replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).trim().match(/^\D?\s*(\d{1,3})$/);  // Arabic digits -> 0-9, then read the number
  return n ? `P${n[1].padStart(2, '0').replace(/^0(?=\d\d$)/, '')}` : '';  // at least two digits: P01, P10, P123
}
function expKey(e) {  // handles X / N / F / K; returns true if the key was used
  const k = keyLetter(e);  // the letter of the key
  if (e.ctrlKey || e.altKey || e.metaKey || !'xnfk'.includes(k) || k.length !== 1) return false;  // not one of our keys
  if (k === 'x') exp.pid ? expEnd() : expStart();  // start or stop
  else if (!exp.pid) return false;  // the other keys only work during a session
  else if (k === 'n') expNext();  // the next task
  else if (k === 'f') expFinish('failed');  // it did not work
  else if (k === 'k') expFinish('skipped');  // leave it out
  return true;  // the key was used
}

let expTick = performance.now();  // time of the last check
setInterval(() => {  // 5 times a second: update the timer and check if the task is done
  const now = performance.now(), dt = (now - expTick) / 1000;  // the time now, and since the last check
  expTick = now;  // remember it for the next check
  const t = exp.task;  // the running task
  if (!t) return;  // no task is running
  t.seconds = (now - t.start) / 1000;  // how long it has been running
  if (state.route === 'tryon' && state.params.id === 'watch' && document.querySelector('.tryon-view.posed')) exp.posedFor += dt;  // time the watch is on the wrist
  if (EXP_TASKS[exp.i][2]()) expFinish('success');  // the task is done
  else if (t.seconds > EXP_LIMIT) expFinish('timeout');  // too long
  else expPanel();  // show the new time
}, 200);  // every 200 milliseconds
