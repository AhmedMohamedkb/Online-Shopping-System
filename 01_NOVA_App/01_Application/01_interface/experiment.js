// Experiment mode (record experiments with users). The person running the test drives it from the keyboard:
//   X  start a session (asks for the participant code, P01 ... P10) / end it
//   N  start the next task      F  mark the running task failed      K  skip it
// A task ends by itself when NOVA sees it done, or after 3 minutes. Each result goes to the experiment logger
// (experiment_logger.py), which saves it in 04_data/experiments/results.csv and answers exp_saved. Until it answers,
// the row is kept in this browser and sent again.
// the row is kept in this browser and sent again. Protocol: 03_Documentation/07_Experiments/Experiment_Protocol.md.
const EXP_TASKS = [  // [name in the results, what the participant is asked, done?]  // [name in the results, what the participant is asked, function that says if it is done]
  ['T1 Sign in', 'Choose a style, then sign in with the lab phone.', () => !!state.user],
  ['T2 Open the headphones', 'Find the Headphones and open them.', () => state.route === 'product' && state.params.id === 'headphones'],
  ['T3 Turn the 3D model', 'Turn the 3D Headphones around with your hand.', () => !!state.rotating],
  ['T4 Add to cart', 'Add the Headphones to your cart.', () => (state.cart.headphones || 0) > 0],
  ['T5 Find with the camera', 'Open the camera and show it a real product.', () => state.route === 'camera' && !!(state.scan && state.scan.cat)],
  ['T6 Try on the watch', 'Try on the Smart Watch on your wrist.', () => exp.posedFor >= 2],
  ['T7 Place the order', 'Place your order.', () => state.route === 'success'],
  ['T8 Edit your history', 'Remove one product from your history.', () => exp.forgot],
  ['T9 Eye tracking', 'Turn on eye tracking and follow the dots.', () => !!state.gazeOn],
];
const EXP_LIMIT = 180;  // seconds before a task counts as timed out
const localTime = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 19);  // date and time as on the wall clock
const exp = { pid: null, session: null, i: -1, task: null, posedFor: 0, forgot: false, queue: [], note: '' };  // the session state: participant, session id, task number, running task, ...

function expPanel() {  // draws the small panel that shows the running task
  let el = document.querySelector('.exp-panel');
  if (!exp.pid) return el && el.remove();  // no session: remove the panel
  el = el || document.body.appendChild(Object.assign(document.createElement('div'), { className: 'exp-panel' }));  // create it if missing
  const t = exp.task, n = EXP_TASKS.length;
  const left = t ? `Task ${exp.i + 1} of ${n}: <b>${EXP_TASKS[exp.i][1]}</b> <span class="exp-time">${Math.floor(t.seconds / 60)}:${String(Math.floor(t.seconds % 60)).padStart(2, '0')}</span>`  // running task and its time m:ss
    : exp.i + 1 < n ? `${exp.note} <b>Press N</b> for task ${exp.i + 2} of ${n}` : `${exp.note} <b>All tasks done.</b> Press X to end, then hand over the questionnaire.`;
  const saved = exp.queue.length ? `<span class="exp-bad">${exp.queue.length} not saved yet</span>` : '<span class="exp-ok">saved</span>';  // save status
  el.innerHTML = `<span class="exp-id">${exp.pid}</span><span>${left}</span><span class="exp-keys">${saved} · N next · F failed · K skip · X end</span>`;
}

function expStart() {  // X: start a session
  const typed = prompt('Participant number (1, 2, 3 …). No names.'), code = participantCode(typed);  // ask for the number
  if (!code) { if (typed) alert('Type a number, never a name.'); return; }  // refuse names
  Object.assign(exp, { pid: code, session: localTime(), i: -1, task: null, note: 'Session started.' });
  expSend({ type: 'exp_start', participant: code, session: exp.session, route: state.route, signed_in: !!state.user });
  if (state.user) toast('warning', 'warning', 'Someone is already signed in', 'Restart NOVA before each participant, so task 1 starts signed out.', 8000);
  expPanel();
}

function expEnd() {  // X again: end the session
  if (exp.task && !confirm(`Task ${exp.i + 1} is still running. End the session anyway? It is saved as failed.`)) return;
  if (exp.task) expFinish('failed');
  expSend({ type: 'exp_end', participant: exp.pid, session: exp.session, tasks_done: exp.i + 1 });
  // The lab phone's account is shared: clear its history so the next participant starts the same way.
  if (state.user && state.user.userId !== 'GUEST') tellActivity('forget_all', []);
  toast('neutral', 'check', `Session ${exp.pid} ended`, 'Restart NOVA before the next participant.', 8000);
  exp.pid = null;
  expPanel();
}

function expNext() {  // N: start the next task
  if (exp.task || exp.i + 1 >= EXP_TASKS.length) return;  // a task is running, or none left
  const [name, , done] = EXP_TASKS[exp.i + 1];
  exp.posedFor = 0; exp.forgot = false;  // reset the task helpers
  if (done()) { exp.note = `${name} is already done on this screen: set it up again, then`; return expPanel(); }  // it would finish at once
  exp.i += 1;
  exp.task = { start: performance.now(), seconds: 0, gestures: 0, pinches: 0, pinchNothing: 0, fists: 0, swipes: 0, circles: 0, unrecognized: 0 };  // timer and gesture counters
  expPanel();
}

function expFinish(result) {  // ends the running task with a result and sends it
  const t = exp.task;
  if (!t) return;
  exp.task = null;
  const seconds = Math.round((performance.now() - t.start) / 100) / 10;  // time, one decimal
  expSend({
    type: 'exp_task', participant: exp.pid, session: exp.session, task_no: exp.i + 1, task: EXP_TASKS[exp.i][0], result, seconds,
    errors: t.unrecognized + t.pinchNothing, gestures: t.gestures, pinches: t.pinches, pinch_nothing: t.pinchNothing, fists: t.fists,  // errors = unrecognized gestures + pinches on nothing
    swipes: t.swipes, circles: t.circles, unrecognized: t.unrecognized, signin: state.user ? state.user.device : '',
    gaze_error: state.gazeError ?? '', ended_at: localTime(),
  });
  exp.note = `${EXP_TASKS[exp.i][0]}: ${result} in ${seconds} s.`;
  expPanel();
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
  if (!msg.ok) toast('warning', 'warning', 'Experiment result not saved', plain(msg.error || ''), 8000);
  expPanel();
}
setInterval(() => {  // the logger was not running, or the hub restarted: send what is still waiting for an answer
  exp.queue.forEach((q) => { if (performance.now() - q.at > 3000) { q.at = performance.now(); send(q.msg); } });  // resend after 3 s without an answer
  if (exp.pid) expPanel();
}, 2000);

function expGesture(msg) {  // counts each gesture during a task
  const t = exp.task;
  if (!t) return;
  t.gestures += 1;
  if (msg.name === 'pinch') { t.pinches += 1; if (!focused) t.pinchNothing += 1; }  // a pinch with nothing highlighted is an error
  else if (msg.name === 'fist') t.fists += 1;
  else if (msg.name.startsWith('swipe')) t.swipes += 1;
  else if (msg.name === 'circle') t.circles += 1;
  else if (msg.name === 'unrecognized') t.unrecognized += 1;
}

// The letter printed on the key in English, whatever the keyboard language is (on an Arabic keyboard C types another letter).
const keyLetter = (e) => (/^Key[A-Z]$/.test(e.code || '') ? e.code[3].toLowerCase() : e.key.toLowerCase());
// "P01", "1" or Arabic digits -> "P01"; anything without a number (a name) -> ''.
function participantCode(text) {
  const n = (text || '').replace(/[٠-٩]/g, (d) => '٠١٢٣٤٥٦٧٨٩'.indexOf(d)).trim().match(/^\D?\s*(\d{1,3})$/);  // Arabic digits -> 0-9, then read the number
  return n ? `P${n[1].padStart(2, '0').replace(/^0(?=\d\d$)/, '')}` : '';  // at least two digits: P01, P10, P123
}
function expKey(e) {  // handles X / N / F / K; returns true if the key was used
  const k = keyLetter(e);
  if (e.ctrlKey || e.altKey || e.metaKey || !'xnfk'.includes(k) || k.length !== 1) return false;  // not one of our keys
  if (k === 'x') exp.pid ? expEnd() : expStart();
  else if (!exp.pid) return false;  // the other keys only work during a session
  else if (k === 'n') expNext();
  else if (k === 'f') expFinish('failed');
  else if (k === 'k') expFinish('skipped');
  return true;
}

let expTick = performance.now();  // time of the last check
setInterval(() => {  // 5 times a second: update the timer and check if the task is done
  const now = performance.now(), dt = (now - expTick) / 1000;
  expTick = now;
  const t = exp.task;
  if (!t) return;
  t.seconds = (now - t.start) / 1000;
  if (state.route === 'tryon' && state.params.id === 'watch' && document.querySelector('.tryon-view.posed')) exp.posedFor += dt;  // time the watch is on the wrist
  if (EXP_TASKS[exp.i][2]()) expFinish('success');  // the task is done
  else if (t.seconds > EXP_LIMIT) expFinish('timeout');  // too long
  else expPanel();
}, 200);
