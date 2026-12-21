// Styles (female / male / prefer not to say; girls, boys and neutral in the code), turning 3D products, face, gaze, control object, product camera and try-on.
// Used by app.js and simple.js.

// ---------- the three looks ----------
const THEMES = { girls: 'Female', boys: 'Male', neutral: 'Prefer not to say' };  // style id -> name shown
// Asked every time NOVA is opened (a new tab); a refresh of the same tab keeps the answer.
function saveTheme(t) { sessionStorage.setItem('nova-theme', t); applyTheme(); tellStyle(); }  // save the chosen style, apply it, tell the context service
function tellStyle() { if (state.theme) send({ type: 'activity', what: 'style', style: state.theme }); }  // tell the context service the style
const tellActivity = (what, products) => !cmp.pid && send({ type: 'activity', what, products });  // tell the context service what the user did (not during the comparison test)
function applyTheme() {  // set the page's style from the saved choice
  const t = sessionStorage.getItem('nova-theme');  // the saved choice
  state.theme = THEMES[t] ? t : null;  // only a known style
  document.body.dataset.theme = state.theme || 'neutral';  // themes.css reads this
}
const plain = (text) => String(text || '').replace(/[<>&"'`]/g, '');  // remove characters that could break the HTML

// ---------- turning a 3D product ----------
let grab = null, letGoAt = 0;  // hand position when last held; when the pinch was lost
const LET_GO = 350;  // ms without a pinch before the model is released (a shorter flicker does not drop it)
function setRotating(id) { state.rotating = id; grab = null; letGoAt = 0; updateViewer(); }  // start (or stop, with null) turning a model
function updateViewer() {  // update the 3D viewer's look and hint text
  const v = document.querySelector('.viewer');  // the 3D view on this page
  if (!v) return;  // there is none
  v.classList.toggle('turning', !!state.rotating);  // change its look while it turns
  v.querySelector('.viewer-hint > span:last-child').textContent = state.rotating  // the hint changes while turning
    ? 'Keep pinching and move your hand · open your fingers to let go' : 'Pinch and hold to turn it';  // while turning / before
}
function rotateByHand(msg) {  // called with every frame message while a model is held
  // Pinched fingers hold the model: moving the hand turns it, twisting the hand rolls it. Opening the fingers lets go.
  if (msg.pose !== 'pinch' || !msg.landmarks) {  // not pinching
    grab = null;  // nothing to compare with
    letGoAt ||= performance.now();  // remember when the pinch was lost
    if (performance.now() - letGoAt > LET_GO) setRotating(null);  // lost long enough: let go
    return;  // done for this picture
  }
  letGoAt = 0;  // the pinch is still there
  const w = msg.landmarks[0], m = msg.landmarks[9];  // wrist and middle knuckle
  const now = { x: m[0], y: m[1], a: Math.atan2((m[1] - w[1]) * 3, (m[0] - w[0]) * 4) };  // hand position and angle (4:3 picture)
  if (grab) {  // compare with the last picture
    const d = now.a - grab.a, twist = Math.atan2(Math.sin(d), Math.cos(d));  // angle change, kept between -pi and pi
    Nova3D.rotate(state.rotating, (now.x - grab.x) * 7, (now.y - grab.y) * 6, Math.abs(twist) > 0.015 ? -twist * 1.4 : 0);  // move -> turn, twist -> roll
  }
  grab = now;  // remember it for the next picture
}

// ---------- facial expression (face_watcher.py) ----------
// The face is shown in the header on Home and on product pages. On a product page a smile or a frown also changes the page.
// Whether the person liked a product is decided only when they leave it, from the whole visit (see leavePage).
// It only suggests: nothing is selected or bought without a pinch.
const MOODS = {  // mood -> text shown in the header
  happy: 'You look happy',  // a smile
  unhappy: 'You look unhappy',  // a frown
  neutral: 'You look neutral',  // nothing special
  none: 'I can’t see your face',  // nobody in front of the camera
};
const MOOD_PAGES = ['home', 'product'];  // the pages that show the face
const FELT = 1.5;  // seconds of smiling or frowning in one visit that say something about the product
const FACE_PARTS = {  // mood -> what is drawn inside the round face
  // round eyes, a big smile and two cheeks
  happy: '<circle cx="14" cy="17" r="2.2"/><circle cx="26" cy="17" r="2.2"/><path class="open" d="M12 22.5h16a8 8 0 0 1-16 0z"/><circle class="cheek" cx="9.5" cy="22.5" r="2.4"/><circle class="cheek" cx="30.5" cy="22.5" r="2.4"/>',
  // worried eyebrows, round eyes and a mouth that goes down
  unhappy: '<path d="M10 14.5l5.5-2.5M30 14.5l-5.5-2.5"/><circle cx="14" cy="19" r="2.2"/><circle cx="26" cy="19" r="2.2"/><path d="M14 29a7.5 7.5 0 0 1 12 0"/>',
  // round eyes and a straight mouth
  neutral: '<circle cx="14" cy="17.5" r="2.2"/><circle cx="26" cy="17.5" r="2.2"/><path d="M14.5 26.5h11"/>',
  // a question mark
  none: '<path d="M16 16.5a4 4 0 1 1 5.5 3.7c-1 .45-1.5 1.1-1.5 2.3"/><circle cx="20" cy="27" r="1.2"/>',
};
// A face in the colors of the store; the look of each mood is in simple.css.
const moodFace = (mood) => `<svg class="mood-face ${mood}" viewBox="0 0 40 40" aria-hidden="true"><circle class="skin" cx="20" cy="20" r="18"/>${FACE_PARTS[mood]}</svg>`;
function moodNote(id) {  // the note on a product page; it stays until the opposite expression, so there is time to use it
  const felt = state.visit && state.visit.id === id ? state.visit.note : null;  // the last smile or frown on this page
  if (felt === 'happy') return `<p class="mood happy">${icon('check')}You seem to like this one.</p>`;  // a smile
  if (felt !== 'unhappy') return '';  // no expression yet: no text
  const others = ((state.context || {}).order || PRODUCTS.map((p) => p.id)).filter((x) => x !== id).slice(0, 2).map(product).filter(Boolean);  // two other products
  // show them as two buttons
  return `<div class="pairs"><p>Not quite right? Try</p>${others.map((x) => `<button class="pair" data-focus data-action="product:${x.id}" data-label="${x.name}">${view3d(x.id)}<b>${x.name}</b></button>`).join('')}</div>`;
}
function startVisit(id) {  // a product page was opened
  // back from "Try it on": the same visit goes on
  state.visit ||= { id, happy: 0, unhappy: 0, since: performance.now(), note: null };
}
function countMood() {  // adds the time since the last change to the expression that was seen
  const v = state.visit, now = performance.now();  // this visit, and the time
  if (!v) return;  // no product is open
  if (state.mood === 'happy' || state.mood === 'unhappy') v[state.mood] += (now - v.since) / 1000;  // seconds of this expression
  v.since = now;  // count from here the next time
}
function leavePage(from) {  // called on every page change, when the new page is already set
  if (from === 'home' && state.route !== 'home') state.verdict = null;  // the message on Home was seen
  const v = state.visit;  // the product that was open
  // still the same product, or only trying it on
  if (!v || state.route === 'tryon' || (state.route === 'product' && state.params.id === v.id)) return;
  countMood();  // the last expression counts too
  state.visit = null;  // this visit is over
  if (state.cart[v.id] || !product(v.id)) return;  // it is in the cart: that says more than a face
  // one expression has to be clearly stronger than the other; if not, NOVA says nothing
  const felt = v.happy >= FELT && v.happy > 2 * v.unhappy ? 'liked' : v.unhappy >= FELT && v.unhappy > 2 * v.happy ? 'disliked' : null;
  if (!felt) return;  // not sure
  const old = (state.context || {}).history || {};  // what was known before
  const before = ['liked', 'disliked'].find((k) => (old[k] || []).includes(v.id)) || null;  // so that Undo can bring it back
  state.verdict = { id: v.id, felt, before };  // Home shows it
  tellActivity(felt, [v.id]);  // save it in the history
  state.homeUntil = performance.now() + 1500;  // the new order arrives in a moment: Home may still take it over
}
function verdictNote() {  // the message on Home about the last product, with a way to correct it
  const v = state.verdict, p = v && product(v.id);  // the message and its product
  if (!p) return '';  // nothing to say
  const liked = v.felt === 'liked';  // or not liked
  // the face, what NOVA understood, what it does with it, and Undo
  return `<div class="verdict">${moodFace(liked ? 'happy' : 'unhappy')}<div><b>You ${liked ? 'seemed' : 'did not seem'} to like ${p.name}</b><small>NOVA shows it ${liked ? 'earlier' : 'later'} from now on</small></div>${btn('Undo', '', { style: 'secondary', size: 'md', action: 'undo-mood' })}</div>`;
}
function newContext() {  // new content arrived while Home is open
  // the person has just come back to Home: draw it again with the new order
  if (performance.now() < (state.homeUntil || 0)) { state.homeUntil = 0; return render(); }
  if (cmp.pid) return;  // the comparison test shows no reasons
  // later the products must not move under a pointing hand, so only the reason on each card changes
  document.querySelectorAll('main .item').forEach((card) => {
    const why = state.context.reasons[card.dataset.action.replace('product:', '')];  // the new reason of this product
    const old = card.querySelector('i');  // the reason on the card now
    if (!why) return old && old.remove();  // there is no reason any more
    (old || card.insertBefore(document.createElement('i'), card.firstChild)).textContent = why;  // write the new one
  });
}
function undoMood() {  // NOVA was wrong: forget what it understood
  const v = state.verdict;  // the message on Home
  if (!v) return;  // nothing to undo
  tellActivity(v.before || 'unrate', [v.id]);  // back to what it was before
  state.verdict = null;  // the message is done
  const note = document.querySelector('.verdict');  // the message on the page
  if (note) {  // it is still there
    note.innerHTML = `${icon('check')}<div><b>Undone. NOVA forgot that.</b></div>`;  // say that it worked, in the same place
    setTimeout(() => note.remove(), 3000);  // take it away after 3 seconds; the products do not move under the hand
  }
  setFocus(document.querySelector('main .item'));  // highlight the first product
}
function showMood() {  // redraw the mood note
  const note = document.querySelector('.mood-note');  // the place for the text
  if (note) note.innerHTML = moodNote(state.params.id);  // simple.css also lights up "Add to cart" on a smile
}
// Face ID only on its sign-in screen, expressions only on Home and product pages: they are heavy and slow the hand down.
let faceMode = null;  // the last face_mode sent
function syncFace() {  // tells the face watcher which features this page needs
  const gaze = !cmp.pid && (state.route === 'gazeCal' || (state.gazeOn && ['home', 'product'].includes(state.route)));  // gaze on calibration, Home and product pages
  // what this page needs
  const want = JSON.stringify({ id: state.route === 'face' && !state.user, mood: !cmp.pid && !!state.user && MOOD_PAGES.includes(state.route) && (state.params.id || 'home'), gaze });
  if (want === faceMode) return;  // nothing changed
  if (JSON.parse(want).mood !== JSON.parse(faceMode || '{}').mood) state.mood = null;  // another page: forget the old mood
  if (send({ type: 'command', cmd: 'face_mode', ...JSON.parse(want) }) !== false) faceMode = want;  // remember it once sent
}
// ---------- gaze (Lab 7) ----------
// The face watcher maps the eyes to the window after a 9-dot calibration and sends `gaze` points (0..1).
// On Home: the card you look at for 1 s gets a soft ring, 2 s in one visit tells the context service you
// looked at it (it moves up the next time Home opens), and every point is kept for the heatmap. Gaze never selects.
const GAZE_DOTS = [[0.5, 0.5], [0.08, 0.1], [0.5, 0.1], [0.92, 0.1], [0.92, 0.5], [0.92, 0.9], [0.5, 0.9], [0.08, 0.9], [0.08, 0.5]];  // the 9 dot positions
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));  // wait for ms milliseconds
const gaze = { at: 0, id: null, since: 0, visit: {}, told: new Set() };  // last time; card looked at and since when; seconds per card this visit; cards already told


async function calibrateGaze() {  // shows the 9 dots one by one
  if (document.body.classList.contains('calibrating')) return;  // already running
  document.body.classList.add('calibrating');  // the page is empty except for the dot
  // make the dot
  const dot = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'gaze-target' }));
  send({ type: 'command', cmd: 'gaze_start' });  // the face watcher starts collecting
  for (const [x, y] of GAZE_DOTS) {  // go through the places
    if (state.route !== 'gazeCal') break;  // the user left the page
    Object.assign(dot.style, { left: `${x * 100}%`, top: `${y * 100}%` });  // move the dot
    dot.classList.remove('shrink'); void dot.offsetWidth; dot.classList.add('shrink');  // restart the shrink animation
    await sleep(500);  // the eyes need a moment to reach the dot
    send({ type: 'command', cmd: 'gaze_point', x, y });  // collect samples for this dot
    await sleep(850);  // look at it for this long
    send({ type: 'command', cmd: 'gaze_point', x: null });  // stop collecting
  }
  dot.remove(); document.body.classList.remove('calibrating');  // remove the dot
  if (state.route === 'gazeCal') send({ type: 'command', cmd: 'gaze_fit' });  // fit the model
}
function onGazeCalibrated(msg) {  // the face watcher finished the calibration
  if (state.route !== 'gazeCal') return;  // the user is on another page
  // it did not work: go to Home and say so
  if (!msg.ok) { go('home'); return toast('neutral', 'search', 'I could not see your eyes well', 'Face the camera in good light. You can do this again in History.'); }
  state.gazeOn = state.gazeReady = true; state.heat = []; state.dwell = {}; state.gazeTime = 0; state.gazeError = msg.error;  // start fresh
  go('home');  // show the products
  toast('live', 'check', 'Ready', 'NOVA now sees which products you look at.');  // say that it works
}
// After signing in, the eyes follow a dot for about 12 seconds (9 places). From then on only the eyes count, never the
// hand. My history has a button that stops all of this.
function begin() {  // "Start" after signing in: first the dot, then Home
  go(state.gazeOn && !state.gazeReady && !cmp.pid ? 'gazeCal' : 'home');  // the dot comes only once for each person
}
function newEyes() {  // somebody else signed in: their eyes are not known yet
  state.gazeReady = false; state.heat = []; state.dwell = {}; state.gazeTime = 0;  // forget everything about the last person
}
function notices(on) {  // whether NOVA notices where this person looks; remembered on this computer
  state.gazeOn = on; state.gazeReady = false;  // save the choice
  localStorage.setItem('nova-notices', on ? 'on' : 'off');  // keep it in this browser
  if (!on) { state.heat = []; state.dwell = {}; state.gazeTime = 0; send({ type: 'command', cmd: 'gaze_start' }); }  // forget it all
  syncFace();  // tell the face watcher
}
function onGaze(msg) {  // a new gaze point arrived
  if (!state.gazeOn || !state.gazeReady) return;  // it is switched off, or not ready
  const now = performance.now(), dt = Math.min((now - gaze.at) / 1000, 0.3);  // seconds since the last point (at most 0.3)
  gaze.at = now;  // the time of this point
  const px = msg.x * innerWidth, py = msg.y * innerHeight;  // point in pixels
  if (state.route !== 'home') return;  // the rest is only for Home
  const card = document.elementFromPoint(px, py)?.closest('main .item');  // the product card under the point
  const id = card ? card.dataset.action.replace('product:', '') : null;  // the id of that product
  // Points on a card are kept relative to that card: Home reorders its cards, and the heat must follow them.
  const r = card && card.getBoundingClientRect();
  state.heat.push(card ? [id, (px - r.left) / r.width, (py - r.top) / r.height] : [null, msg.x, msg.y]);  // save the point
  if (state.heat.length > 6000) state.heat.shift();  // keep at most 6000 points
  state.gazeTime += dt;  // one more piece of time
  if (id !== gaze.id) { gaze.id = id; gaze.since = now; }  // a different card: restart its timer
  document.querySelectorAll('main .item.gazed').forEach((e) => e !== card && e.classList.remove('gazed'));  // remove the ring from other cards
  if (!id) return;  // not looking at a product
  state.dwell[id] = (state.dwell[id] || 0) + dt;  // total time on this product
  gaze.visit[id] = (gaze.visit[id] || 0) + dt;  // time on it in this visit
  if (now - gaze.since > 1000) card.classList.add('gazed');  // 1 s: soft ring
  if (gaze.visit[id] >= 2 && !gaze.told.has(id)) { gaze.told.add(id); tellActivity('looked', [id]); }  // 2 s: tell the context service once
}
function newHomeVisit() { gaze.visit = {}; gaze.told = new Set(); gaze.id = null; }  // Home opened again: reset the visit counters
// The heatmap: the Home page as it was, with where the eyes rested drawn over it (blue = a little, red = a lot).
function syncHeat() {
  const old = document.querySelector('.heat-canvas');  // the drawing, if it is already there
  if (state.route !== 'heatmap' || !state.heat.length) return old && old.remove();  // not on the heatmap page: remove the drawing
  // make a new one if there is none
  const c = old || document.body.appendChild(Object.assign(document.createElement('canvas'), { className: 'heat-canvas' }));
  const w = c.width = innerWidth, h = c.height = innerHeight, g = c.getContext('2d'), r = Math.round(Math.min(w, h) * 0.07);  // canvas size and blob radius
  for (const [id, a, b] of state.heat) {  // draw a soft blob for every point
    const box = id && document.querySelector(`main [data-heat="${id}"]`)?.getBoundingClientRect();  // the card's place now
    if (id && !box) continue;  // this product is not on the page
    const x = box ? (box.left + a * box.width) / w : a, y = box ? (box.top + b * box.height) / h : b;  // point position (0..1)
    const blob = g.createRadialGradient(x * w, y * h, 0, x * w, y * h, r);  // a soft round spot
    blob.addColorStop(0, 'rgba(0,0,0,0.06)'); blob.addColorStop(1, 'rgba(0,0,0,0)');  // a little darker in the middle
    g.fillStyle = blob; g.fillRect(x * w - r, y * h - r, 2 * r, 2 * r);  // draw it
  }
  const img = g.getImageData(0, 0, w, h), d = img.data;  // read the pixels back
  let top = 1;  // starts with the smallest value
  for (let i = 3; i < d.length; i += 4) top = Math.max(top, d[i]);  // the strongest spot
  const ramp = [[40, 90, 255], [0, 200, 120], [255, 210, 0], [255, 40, 0]];  // blue -> green -> yellow -> red
  for (let i = 0; i < d.length; i += 4) {  // color every pixel by its strength
    const a = d[i + 3] / top;  // how strong this pixel is
    if (!a) continue;  // nothing here
    const s = a * (ramp.length - 1), k = Math.min(Math.floor(s), ramp.length - 2), f = s - k;  // between which two colors
    for (let j = 0; j < 3; j++) d[i + j] = ramp[k][j] + (ramp[k + 1][j] - ramp[k][j]) * f;  // mix them
    d[i + 3] = 60 + 150 * a;  // see-through, more where stronger
  }
  g.putImageData(img, 0, 0);  // put the colors on the page
}

// A registered phone signs in by itself only after the user chose "With my phone".
let btAuto = null;  // the last bt_auto value sent
function syncPhone() {  // called on every page change
  const want = state.route === 'welcome' && !state.user && !state.params.fresh;  // not while a new account is made
  // tell the Bluetooth service only when it changes
  if (want !== btAuto && send({ type: 'command', cmd: 'bt_auto', on: want }) !== false) btAuto = want;
}
function onMood(msg) {  // the face watcher saw a new expression
  countMood();  // the expression before this one is over
  state.mood = state.face = msg.mood;  // remember the new one
  if (state.visit && (msg.mood === 'happy' || msg.mood === 'unhappy')) state.visit.note = msg.mood;  // the note on the product page
  if (state.route === 'product') showMood();  // show the note
  renderHeader();  // the header shows the face and "You look ..."
}

// ---------- the control object ----------
// A colored object held in front of the laptop camera drives the store (gesture_service.py, color_object.py):
// up = next item, down = previous, right = select, left = back. Put it away and the hand works as usual.
function onControl(msg) {  // the object came into view or went away
  state.control = !!msg.on; state.controlMove = null;  // remember if it is there
  if (state.rotating) setRotating(null);  // let go of the 3D model
  renderGuide();  // the footer shows its moves
}
// The dot shows where the object is between home (middle) and the four end spots (edge): it turns solid when home.
function moveStick(stick) {
  const dot = document.querySelector('.stick i');  // the small dot in the footer
  if (!dot || !stick) return;  // it is not shown
  dot.style.transform = `translate(${stick[0] * 20}px, ${stick[1] * 20}px)`;  // move the dot
  // is the object at home
  dot.parentElement.classList.toggle('home', Math.max(Math.abs(stick[0]), Math.abs(stick[1])) < 0.35);
}
function onControlMove(name) {  // the object made a move: up / down / left / right
  // the object may not be used right now
  if (state.camera !== 'on' || state.route === 'signin' || cmpBlocks('object')) return;
  cmpAction(name);  // count it in the comparison test
  state.controlMove = name; renderGuide();  // light up the move in the footer
  clearTimeout(onControlMove.timer);  // stop the old timer
  onControlMove.timer = setTimeout(() => { state.controlMove = null; renderGuide(); }, 700);  // for 0.7 s
  if (name === 'right') return focused && run(focused);  // right = select
  if (name === 'left') return cancel();  // left = back
  // The page's own items in reading order (not the menu at the top); the 3D view needs a hand to turn it.
  const root = document.querySelector('.overlay') || document.querySelector('main');
  // everything that can be selected
  const items = [...root.querySelectorAll('[data-focus]')].filter((e) => !e.classList.contains('viewer'));
  if (!items.length) return;  // there is nothing
  const i = items.indexOf(focused), n = items.length;  // where we are, and how many there are
  setFocus(items[i < 0 ? 0 : (i + (name === 'up' ? 1 : -1) + n) % n]);  // up = next, down = previous (wraps round)
}

// ---------- finding products with the camera ----------
// A hand that holds a product looks like a fist or a pinch. So on the camera page the hand does nothing until it
// shows an open palm, which an empty hand can do and a full one cannot. Returns true while it must be ignored.
function handIsBusy(msg) {
  if (cmpBlocks('hand')) return true;  // the comparison test locks the hand
  if (state.route !== 'camera' || !state.scan) return false;  // only on the camera page
  const s = state.scan, now = performance.now();  // the state of the camera page, and the time
  if (msg && msg.type === 'frame') {  // a new hand picture
    if (msg.landmarks) s.seenAt = now;  // the hand is in view
    else if (now - (s.seenAt || 0) > 800) s.handOn = false;  // gone for 0.8 s: hand control off
    s.palmAt = msg.pose === 'palm' ? s.palmAt || now : 0;  // since when an open palm is shown
    if (s.palmAt && now - s.palmAt > 600) s.handOn = true;  // palm for 0.6 s: hand control on
    const tip = document.querySelector('.scan-hand');  // the text about the hand
    // say if the hand works
    if (tip) tip.textContent = s.handOn ? 'Hand control is ON: point, then pinch' : 'Hand control is off. To use it: put the product down and show an open palm';
    document.querySelector('.scan')?.classList.toggle('hand-on', !!s.handOn);  // change the look of the page
  }
  return !s.handOn;  // busy while the hand is off
}

// $1 for objects: the object finder recognizes the path of the product you hold (object_gesture).
const MOVES = { circle: 'circle', swipe_left: 'moved left', swipe_right: 'moved right', swipe_up: 'moved up', swipe_down: 'moved down' };  // move -> words shown
function onObjectMove(msg) {  // called when the product was moved
  const p = product(msg.cat);  // the product
  if (state.route !== 'camera' || !p || !MOVES[msg.name]) return;  // not on the camera page, or an unknown movement
  if (msg.name !== 'circle') return toast('neutral', 'camera', `${p.name} ${MOVES[msg.name]}`, 'Move it once around the ring to open its page.');  // a line: just say so
  toast('action', 'camera', 'Circle recognized', `Opening the ${p.name}. Make a fist to come back.`);  // say what happens
  go('product', { id: p.id });  // a circle opens the product
}

// ---------- AR virtual try-on ----------
// The gesture service sends the camera picture and where the watch / phone goes on the hand (tryon.py); the model
// is drawn by nova3d.js in a canvas placed over the picture at that spot.
const TRYON_TIP = { watch: 'Show me the back of your wrist', headphones: 'Look at the camera' };  // kinds that are worn
// Kinds that are held in the palm at their real size, with the usual length of their longest side in cm ("cm" in
// product.json says it better for one product).
const HELD = { phone: 15, tablet: 20, mouse: 12, charger: 7, speaker: 12, powerbank: 14, gamepad: 15, camera: 11 };
const PALM_CM = 9.5;  // from the wrist to the middle knuckle
const tipFor = (p) => TRYON_TIP[p.kind] || 'Hold up your open hand';  // the text for this kind of product
const canTry = (p) => !!p && (p.kind in TRYON_TIP || p.kind in HELD) && p.wear !== false;  // can it be tried on
let tryonOn = null;  // what the gesture service was told: 'hand', 'head' or null
function syncTryon() {  // start / stop the try-on pictures with the screen
  // on the head, on the hand, or not at all
  const want = state.route !== 'tryon' ? null : (product(state.params.id) || {}).kind === 'headphones' ? 'head' : 'hand';
  // tell the gesture service only when it changes
  if (want !== tryonOn && send({ type: 'command', cmd: want ? 'tryon_start' : 'tryon_stop', on: want }) !== false) tryonOn = want;
}
function onTryon(msg) {  // a new try-on picture and pose
  const view = state.route === 'tryon' && document.querySelector('.tryon-view');  // the picture of the try-on page
  if (!view) return;  // the page is not open
  if (msg.image) { view.querySelector('.scan-view').src = `data:image/jpeg;base64,${msg.image}`; view.classList.add('live'); }  // show the picture
  const id = state.params.id, kind = product(id).kind, held = kind in HELD, pose = msg.pose && msg.pose[held ? 'phone' : kind], cv = view.querySelector('.tryon-model');  // this product's pose
  view.classList.toggle('posed', !!pose);  // change the look when a hand is seen
  // the text over the picture
  const tip = pose ? `The ${product(id).name} follows ${kind === 'headphones' ? 'your head' : 'your hand'}` : tipFor(product(id)), status = view.querySelector('.tryon-status');
  if (status.textContent !== tip) status.textContent = tip;  // write it only when it changed
  if (!pose) return;  // no hand: nothing to place
  const w = view.clientWidth, h = view.clientHeight, side = pose.size * w * (held ? ((product(id).cm || HELD[kind]) / PALM_CM) * Nova3D.perUnit(id) : 1);  // model size in pixels
  Object.assign(cv.style, { left: `${pose.x * w - side / 2}px`, top: `${pose.y * h - side / 2}px`, width: `${side}px`, height: `${side}px` });  // place the 3D canvas on the hand
  Nova3D.setPose(id, pose.R);  // turn the model like the hand
}

let scanning = false;  // whether scan_start was sent
function startOrStopScan() {  // start or stop YOLO with the camera page
  const want = state.route === 'camera';  // is the camera page open
  if (want) { state.scan ||= { status: 'starting', cat: null }; renderScanResults(); }  // start with an empty result
  // tell the finder only when it changes
  if (want !== scanning && send({ type: 'command', cmd: want ? 'scan_start' : 'scan_stop' }) !== false) scanning = want;
}
function onScan(msg) {  // called for every picture of the finder
  if (state.route !== 'camera') return;  // the page is not open
  const s = state.scan, was = JSON.stringify([s.status, s.error, s.answer, s.slow]);  // the state now, and how it was
  if (msg.image) {  // show the live picture
    document.querySelector('.scan-view').src = `data:image/jpeg;base64,${msg.image}`;  // the camera picture
    document.querySelector('.scan').classList.add('live');  // hide the waiting text
  }
  if (msg.state === 'found' && !s.live) s.handOn = false;  // a product was just picked up
  s.live = msg.state === 'found' ? msg.cat : null;  // the kind that is seen now
  s.status = msg.error ? 'error' : 'on'; s.error = msg.error;  // is there an error
  if (msg.state === 'found') { s.cat = msg.cat; s.answer = { kind: msg.cat, products: msg.products || [] }; }  // the answer stays until there is another one
  else if (msg.state === 'other') { s.cat = null; s.answer = { thing: msg.thing }; }  // something that is not a device
  if (msg.state !== 'thinking') s.unsure = 0;  // it is sure
  else s.unsure ||= performance.now();  // since when it is not sure
  s.slow = !!s.unsure && performance.now() - s.unsure > 2500;  // it cannot tell for a while: ask to turn the device
  // which camera is used
  const where = msg.source === 'phone' ? 'Phone camera · ' : msg.source === 'laptop' ? 'Laptop camera · ' : '';
  // the text over the picture
  document.querySelector('.scan-status').textContent = where + (msg.error ? 'Not available' : s.live ? `${KINDS[s.live].name} found` : s.slow ? 'Move it closer, or turn it a little' : msg.state === 'thinking' ? 'Looking…' : 'Ready');
  // YOLO's box, which follows the held thing, with CLIP's name on it
  const held = document.querySelector('.held-box');
  held.classList.toggle('on', !!msg.box); held.classList.toggle('sure', !!s.live);  // show the box when there is one
  // put it round the device
  if (msg.box) Object.assign(held.style, { left: `${msg.box[0] * 100}%`, top: `${msg.box[1] * 100}%`, width: `${(msg.box[2] - msg.box[0]) * 100}%`, height: `${(msg.box[3] - msg.box[1]) * 100}%` });
  held.firstElementChild.textContent = s.live ? KINDS[s.live].name : '…';  // its name, or dots while it thinks
  // the ring: shown once a product we sell is known
  const ring = document.querySelector('.scan-ring'), lit = msg.ring || [];
  ring.classList.toggle('on', !!(s.answer && s.answer.products && s.answer.products.length) && !msg.error);  // show the ring
  // light up the parts that were passed
  ring.querySelectorAll('path').forEach((p, i) => p.classList.toggle('lit', lit.includes(i)));
  const dot = ring.querySelector('.dot'), view = document.querySelector('.scan');  // the dot on the ring
  dot.classList.toggle('on', !!msg.at);  // show it when the product moves
  // put it where the product is
  if (msg.at) { dot.setAttribute('cx', ((msg.at[0] - 0.5) * 100 * view.clientWidth) / view.clientHeight); dot.setAttribute('cy', (msg.at[1] - 0.5) * 100); }
  // draw the result only when it changed
  if (JSON.stringify([s.status, s.error, s.answer, s.slow]) !== was) renderScanResults();
}

// ---------- the store's data ----------
// Who the orders belong to: the signed-in person, or this visit of a guest.
function buyer() {
  const id = state.user && state.user.userId;  // the signed-in user
  if (id && id !== 'GUEST') return id;  // a user with an account
  let guest = sessionStorage.getItem('nova-guest');  // the number of this guest
  if (!guest) sessionStorage.setItem('nova-guest', guest = `GUEST-${crypto.randomUUID()}`);  // make one if there is none
  return guest;  // give it back
}
// The products changed (admin page, or an order). Home waits until it is opened again, so nothing moves under the hand.
async function onCatalog() {
  await loadCatalog();  // read the products again
  for (const id of Object.keys(state.cart)) if (!product(id)) delete state.cart[id];  // no longer sold
  if (['product', 'tryon'].includes(state.route) && !product(state.params.id)) go('home');  // this product is gone: go to Home
  else if (state.route === 'cart') render();  // show the new prices
  renderHeader();  // the number in the cart may be new
}
