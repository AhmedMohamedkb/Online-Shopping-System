// Styles (girls / boys / neutral), turning 3D products, face, gaze, control object, product camera and try-on.
// Used by app.js and simple.js.

// ---------- girls / boys / neutral look ----------
const THEMES = { girls: 'Girl', boys: 'Boy', neutral: 'Neutral' };  // style id -> name shown
// Asked every time NOVA is opened (a new tab); a refresh of the same tab keeps the answer.
function saveTheme(t) { sessionStorage.setItem('nova-theme', t); applyTheme(); tellStyle(); }  // save the chosen style, apply it, tell the context service
function tellStyle() { if (state.theme) send({ type: 'activity', what: 'style', style: state.theme }); }  // tell the context service the style
const tellActivity = (what, products) => !cmp.pid && send({ type: 'activity', what, products });  // tell the context service what the user did (not during the comparison test)
function applyTheme() {  // set the page's style from the saved choice
  const t = sessionStorage.getItem('nova-theme');
  state.theme = THEMES[t] ? t : null;  // only a known style
  document.body.dataset.theme = state.theme || 'neutral';  // themes.css reads this
}
const plain = (text) => String(text || '').replace(/[<>&"'`]/g, '');  // remove characters that could break the HTML

// ---------- turning a 3D product ----------
let grab = null, letGoAt = 0;  // hand position when last held; when the pinch was lost
const LET_GO = 350;  // ms without a pinch before the model is released (a shorter flicker does not drop it)
function setRotating(id) { state.rotating = id; grab = null; letGoAt = 0; updateViewer(); }  // start (or stop, with null) turning a model
function updateViewer() {  // update the 3D viewer's look and hint text
  const v = document.querySelector('.viewer');
  if (!v) return;
  v.classList.toggle('turning', !!state.rotating);
  v.querySelector('.viewer-hint > span:last-child').textContent = state.rotating  // the hint changes while turning
    ? 'Keep pinching and move your hand · open your fingers to let go' : 'Pinch and hold to turn it';  // while turning / before
}
function rotateByHand(msg) {  // called with every frame message while a model is held
  // Pinched fingers hold the model: moving the hand turns it, twisting the hand rolls it. Opening the fingers lets go.
  if (msg.pose !== 'pinch' || !msg.landmarks) {  // not pinching
    grab = null;
    letGoAt ||= performance.now();  // remember when the pinch was lost
    if (performance.now() - letGoAt > LET_GO) setRotating(null);  // lost long enough: let go
    return;
  }
  letGoAt = 0;
  const w = msg.landmarks[0], m = msg.landmarks[9];  // wrist and middle knuckle
  const now = { x: m[0], y: m[1], a: Math.atan2((m[1] - w[1]) * 3, (m[0] - w[0]) * 4) };  // hand position and angle (4:3 picture)
  if (grab) {  // compare with the last picture
    const d = now.a - grab.a, twist = Math.atan2(Math.sin(d), Math.cos(d));  // angle change, kept between -pi and pi
    Nova3D.rotate(state.rotating, (now.x - grab.x) * 7, (now.y - grab.y) * 6, Math.abs(twist) > 0.015 ? -twist * 1.4 : 0);  // move -> turn, twist -> roll
  }
  grab = now;
}
function turnByKey(key) {  // arrow keys turn, Q / E roll, R resets
  const k = key.toLowerCase(), s = 0.15;  // s = turn step
  if (k === 'r') return Nova3D.reset(state.rotating);
  Nova3D.rotate(state.rotating, { arrowleft: -s, arrowright: s }[k] || 0, { arrowup: -s, arrowdown: s }[k] || 0, { q: s, e: -s }[k] || 0);
}

// ---------- facial expression (face_watcher.py) ----------
// A smile or a frown on a product page is remembered by the context service and changes the page at once.
// It only suggests: nothing is selected or bought without a pinch.
const MOODS = { happy: 'happy', unhappy: 'unsure', neutral: 'neutral' };  // mood -> word shown in the header
function react(id) {  // tell the context service about a smile or a frown on this product
  if (state.mood === 'happy' || state.mood === 'unhappy') tellActivity(state.mood === 'happy' ? 'liked' : 'disliked', [id]);
}
function moodNote(id) {  // the note shown on a product page for the current mood
  if (state.mood === 'happy') return `<p class="mood happy">${icon('check')}You seem to like this one.</p>`;
  if (state.mood !== 'unhappy') return '';
  const others = ((state.context || {}).order || PRODUCTS.map((p) => p.id)).filter((x) => x !== id).slice(0, 2).map(product).filter(Boolean);  // two other products
  return `<div class="pairs"><p>Not quite right? Try</p>${others.map((x) => `<button class="pair" data-focus data-action="product:${x.id}" data-label="${x.name}">${view3d(x.id)}<b>${x.name}</b></button>`).join('')}</div>`;
}
function showMood() {  // redraw the mood note
  const note = document.querySelector('.mood-note');
  if (note) note.innerHTML = moodNote(state.params.id);  // simple.css also lights up "Add to cart" on a smile
}
// Face ID only on its sign-in screen, expressions only on product pages: they are heavy and slow the hand down.
let faceMode = null;  // the last face_mode sent
function syncFace() {  // tells the face watcher which features this page needs
  const gaze = !cmp.pid && (state.route === 'gazeCal' || (state.gazeOn && ['home', 'product'].includes(state.route)));  // gaze on calibration, Home and product pages
  const want = JSON.stringify({ id: state.route === 'face' && !state.user, mood: !cmp.pid && state.route === 'product' && !!state.user, gaze });
  if (want === faceMode) return;  // nothing changed
  if (!JSON.parse(want).mood) state.mood = null;  // forget the mood when it is not read
  if (send({ type: 'command', cmd: 'face_mode', ...JSON.parse(want) }) !== false) faceMode = want;  // remember it once sent
}
// ---------- gaze (Lab 7) ----------
// The face watcher maps the eyes to the window after a 9-dot calibration and sends `gaze` points (0..1).
// On Home: the card you look at for 1 s gets a soft ring, 2 s in one visit tells the context service you
// looked at it (it moves up the next time Home opens), and every point is kept for the heatmap. Gaze never selects.
const GAZE_DOTS = [[0.08, 0.1], [0.5, 0.1], [0.92, 0.1], [0.08, 0.5], [0.5, 0.5], [0.92, 0.5], [0.08, 0.9], [0.5, 0.9], [0.92, 0.9]];  // the 9 dot positions
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));  // wait for ms milliseconds
const gaze = { at: 0, id: null, since: 0, visit: {}, told: new Set(), dot: null };  // last time; card looked at and since when; seconds per card this visit; cards already told; debug dot


async function calibrateGaze() {  // shows the 9 dots one by one
  if (document.body.classList.contains('calibrating')) return;  // already running
  document.body.classList.add('calibrating');
  const dot = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'gaze-target' }));
  send({ type: 'command', cmd: 'gaze_start' });  // the face watcher starts collecting
  for (const [x, y] of GAZE_DOTS) {
    if (state.route !== 'gazeCal') break;  // the user left the page
    Object.assign(dot.style, { left: `${x * 100}%`, top: `${y * 100}%` });  // move the dot
    dot.classList.remove('shrink'); void dot.offsetWidth; dot.classList.add('shrink');  // restart the shrink animation
    await sleep(600);  // the eyes need a moment to reach the dot
    send({ type: 'command', cmd: 'gaze_point', x, y });  // collect samples for this dot
    await sleep(1100);
    send({ type: 'command', cmd: 'gaze_point', x: null });  // stop collecting
  }
  dot.remove(); document.body.classList.remove('calibrating');
  if (state.route === 'gazeCal') send({ type: 'command', cmd: 'gaze_fit' });  // fit the model
}
function onGazeCalibrated(msg) {  // the face watcher finished the calibration
  if (!msg.ok) return toast('warning', 'warning', 'Eye tracking did not start', 'I could not see your eyes well enough. Face the camera in good light and try again.');
  state.gazeOn = true; state.heat = []; state.dwell = {}; state.gazeTime = 0; state.gazeError = msg.error;  // start fresh
  toast('live', 'check', 'Eye tracking is on', `About ${Math.round(msg.error * 100)}% of the screen off. Press G to see where NOVA thinks you look.`, 6000);
  go('home');
}
function onGaze(msg) {  // a new gaze point arrived
  if (!state.gazeOn) return;
  const now = performance.now(), dt = Math.min((now - gaze.at) / 1000, 0.3);  // seconds since the last point (at most 0.3)
  gaze.at = now;
  const px = msg.x * innerWidth, py = msg.y * innerHeight;  // point in pixels
  if (gaze.dot) Object.assign(gaze.dot.style, { left: `${px}px`, top: `${py}px` });  // move the debug dot (key G)
  if (state.route !== 'home') return;  // the rest is only for Home
  const card = document.elementFromPoint(px, py)?.closest('main .item');  // the product card under the point
  const id = card ? card.dataset.action.replace('product:', '') : null;
  // Points on a card are kept relative to that card: Home reorders its cards, and the heat must follow them.
  const r = card && card.getBoundingClientRect();
  state.heat.push(card ? [id, (px - r.left) / r.width, (py - r.top) / r.height] : [null, msg.x, msg.y]);
  if (state.heat.length > 6000) state.heat.shift();  // keep at most 6000 points
  state.gazeTime += dt;
  if (id !== gaze.id) { gaze.id = id; gaze.since = now; }  // a different card: restart its timer
  document.querySelectorAll('main .item.gazed').forEach((e) => e !== card && e.classList.remove('gazed'));  // remove the ring from other cards
  if (!id) return;
  state.dwell[id] = (state.dwell[id] || 0) + dt;  // total time on this product
  gaze.visit[id] = (gaze.visit[id] || 0) + dt;  // time on it in this visit
  if (now - gaze.since > 1000) card.classList.add('gazed');  // 1 s: soft ring
  if (gaze.visit[id] >= 2 && !gaze.told.has(id)) { gaze.told.add(id); tellActivity('looked', [id]); }  // 2 s: tell the context service once
}
function newHomeVisit() { gaze.visit = {}; gaze.told = new Set(); gaze.id = null; }  // Home opened again: reset the visit counters
function toggleGazeDot() {  // key G: show or hide a dot where NOVA thinks you look
  if (gaze.dot) { gaze.dot.remove(); gaze.dot = null; return; }
  gaze.dot = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'gaze-dot' }));
}
// The heatmap: the Home page as it was, with where the eyes rested drawn over it (blue = a little, red = a lot).
function syncHeat() {
  const old = document.querySelector('.heat-canvas');
  if (state.route !== 'heatmap' || !state.heat.length) return old && old.remove();  // not on the heatmap page: remove the drawing
  const c = old || document.body.appendChild(Object.assign(document.createElement('canvas'), { className: 'heat-canvas' }));
  const w = c.width = innerWidth, h = c.height = innerHeight, g = c.getContext('2d'), r = Math.round(Math.min(w, h) * 0.07);  // canvas size and blob radius
  for (const [id, a, b] of state.heat) {  // draw a soft blob for every point
    const box = id && document.querySelector(`main [data-heat="${id}"]`)?.getBoundingClientRect();  // the card's place now
    if (id && !box) continue;
    const x = box ? (box.left + a * box.width) / w : a, y = box ? (box.top + b * box.height) / h : b;  // point position (0..1)
    const blob = g.createRadialGradient(x * w, y * h, 0, x * w, y * h, r);
    blob.addColorStop(0, 'rgba(0,0,0,0.06)'); blob.addColorStop(1, 'rgba(0,0,0,0)');  // a little darker in the middle
    g.fillStyle = blob; g.fillRect(x * w - r, y * h - r, 2 * r, 2 * r);
  }
  const img = g.getImageData(0, 0, w, h), d = img.data;  // read the pixels back
  let top = 1;
  for (let i = 3; i < d.length; i += 4) top = Math.max(top, d[i]);  // the strongest spot
  const ramp = [[40, 90, 255], [0, 200, 120], [255, 210, 0], [255, 40, 0]];  // blue -> green -> yellow -> red
  for (let i = 0; i < d.length; i += 4) {  // color every pixel by its strength
    const a = d[i + 3] / top;
    if (!a) continue;
    const s = a * (ramp.length - 1), k = Math.min(Math.floor(s), ramp.length - 2), f = s - k;  // between which two colors
    for (let j = 0; j < 3; j++) d[i + j] = ramp[k][j] + (ramp[k + 1][j] - ramp[k][j]) * f;  // mix them
    d[i + 3] = 60 + 150 * a;  // see-through, more where stronger
  }
  g.putImageData(img, 0, 0);
}

// A registered phone signs in by itself only after the user chose "With my phone".
let btAuto = null;  // the last bt_auto value sent
function syncPhone() {
  const want = state.route === 'welcome' && !state.user;
  if (want !== btAuto && send({ type: 'command', cmd: 'bt_auto', on: want }) !== false) btAuto = want;
}
function onMood(msg) {  // the face watcher saw a new expression
  state.mood = msg.mood;
  if (state.route === 'product') { react(state.params.id); showMood(); }
  renderHeader();  // the header shows "You look ..."
}

// ---------- the control object ----------
// A colored object held in front of the laptop camera drives the store (gesture_service.py, color_object.py):
// up = next item, down = previous, right = select, left = back. Put it away and the hand works as usual.
function onControl(msg) {  // the object came into view or went away
  state.control = !!msg.on; state.controlMove = null;
  if (state.rotating) setRotating(null);
  renderGuide();  // the footer shows its moves
}
// The dot shows where the object is between home (middle) and the four end spots (edge): it turns solid when home.
function moveStick(stick) {
  const dot = document.querySelector('.stick i');
  if (!dot || !stick) return;
  dot.style.transform = `translate(${stick[0] * 20}px, ${stick[1] * 20}px)`;
  dot.parentElement.classList.toggle('home', Math.max(Math.abs(stick[0]), Math.abs(stick[1])) < 0.35);
}
function onControlMove(name) {  // the object made a move: up / down / left / right
  if (state.camera !== 'on' || state.route === 'signin' || cmpBlocks('object')) return;
  cmpAction(name);  // count it in the comparison test
  state.controlMove = name; renderGuide();  // light up the move in the footer
  clearTimeout(onControlMove.timer);
  onControlMove.timer = setTimeout(() => { state.controlMove = null; renderGuide(); }, 700);  // for 0.7 s
  if (name === 'right') return focused && run(focused);  // right = select
  if (name === 'left') return cancel();  // left = back
  // The page's own items in reading order (not the menu at the top); the 3D view needs a hand to turn it.
  const root = document.querySelector('.overlay') || document.querySelector('main');
  const items = [...root.querySelectorAll('[data-focus]')].filter((e) => !e.classList.contains('viewer'));
  if (!items.length) return;
  const i = items.indexOf(focused), n = items.length;
  setFocus(items[i < 0 ? 0 : (i + (name === 'up' ? 1 : -1) + n) % n]);  // up = next, down = previous (wraps round)
}

// ---------- finding products with the camera ----------
// A hand that holds a product looks like a fist or a pinch. So on the camera page the hand does nothing until it
// shows an open palm, which an empty hand can do and a full one cannot. Returns true while it must be ignored.
function handIsBusy(msg) {
  if (cmpBlocks('hand')) return true;  // the comparison test locks the hand
  if (state.route !== 'camera' || !state.scan) return false;  // only on the camera page
  const s = state.scan, now = performance.now();
  if (msg && msg.type === 'frame') {
    if (msg.landmarks) s.seenAt = now;  // the hand is in view
    else if (now - (s.seenAt || 0) > 800) s.handOn = false;  // gone for 0.8 s: hand control off
    s.palmAt = msg.pose === 'palm' ? s.palmAt || now : 0;  // since when an open palm is shown
    if (s.palmAt && now - s.palmAt > 600) s.handOn = true;  // palm for 0.6 s: hand control on
    const tip = document.querySelector('.scan-hand');
    if (tip) tip.textContent = s.handOn ? 'Hand control is ON: point, then pinch' : 'Hand control is off. To use it: put the product down and show an open palm';
    document.querySelector('.scan')?.classList.toggle('hand-on', !!s.handOn);
  }
  return !s.handOn;
}

// $1 for objects: the object finder recognizes the path of the product you hold (object_gesture).
const MOVES = { circle: 'circle', swipe_left: 'moved left', swipe_right: 'moved right', swipe_up: 'moved up', swipe_down: 'moved down' };  // move -> words shown
function onObjectMove(msg) {
  const p = product(msg.cat);
  if (state.route !== 'camera' || !p || !MOVES[msg.name]) return;
  if (msg.name !== 'circle') return toast('neutral', 'camera', `${p.name} ${MOVES[msg.name]}`, 'Draw a circle with it to open its page.');  // a line: just say so
  toast('action', 'camera', 'Circle recognized', `Opening the ${p.name}. Make a fist to come back.`);
  go('product', { id: p.id });  // a circle opens the product
}

// ---------- AR virtual try-on ----------
// The gesture service sends the camera picture and where the watch / phone goes on the hand (tryon.py); the model
// is drawn by nova3d.js in a canvas placed over the picture at that spot.
const TRYON = ['watch', 'phone'];  // products that can be tried on
const TRYON_TIP = { watch: 'Show me your wrist', phone: 'Hold up your open hand' };  // hint before the hand is found
let tryonOn = false;  // whether tryon_start was sent
function syncTryon() {  // start or stop the try-on stream with the page
  const want = state.route === 'tryon';
  if (want !== tryonOn && send({ type: 'command', cmd: want ? 'tryon_start' : 'tryon_stop' }) !== false) tryonOn = want;
}
function onTryon(msg) {  // a new try-on picture and pose
  const view = state.route === 'tryon' && document.querySelector('.tryon-view');
  if (!view) return;
  if (msg.image) { view.querySelector('.scan-view').src = `data:image/jpeg;base64,${msg.image}`; view.classList.add('live'); }  // show the picture
  const id = state.params.id, pose = msg.pose && msg.pose[id], cv = view.querySelector('.tryon-model');  // this product's pose
  view.classList.toggle('posed', !!pose);
  const tip = pose ? `The ${product(id).name} follows your hand` : TRYON_TIP[id], status = view.querySelector('.tryon-status');
  if (status.textContent !== tip) status.textContent = tip;
  if (!pose) return;  // no hand: nothing to place
  const w = view.clientWidth, h = view.clientHeight, side = pose.size * w;  // model size in pixels
  Object.assign(cv.style, { left: `${pose.x * w - side / 2}px`, top: `${pose.y * h - side / 2}px`, width: `${side}px`, height: `${side}px` });  // place the 3D canvas on the hand
  Nova3D.setPose(id, pose.R);  // turn the model like the hand
}

let scanning = false;  // whether scan_start was sent
function startOrStopScan() {  // start or stop YOLO with the camera page
  const want = state.route === 'camera';
  if (want) { state.scan ||= { status: 'starting', cat: null }; renderScanResults(); }
  if (want !== scanning && send({ type: 'command', cmd: want ? 'scan_start' : 'scan_stop' }) !== false) scanning = want;
}
function onScan(msg) {  // a new YOLO result
  if (state.route !== 'camera') return;
  const boxes = msg.boxes || [], cat = msg.cat || state.scan.cat, status = msg.error ? 'error' : 'on';  // keep the last found product
  if (msg.image) {  // show the live picture
    document.querySelector('.scan-view').src = `data:image/jpeg;base64,${msg.image}`;
    document.querySelector('.scan').classList.add('live');
  }
  document.querySelector('.scan-boxes').innerHTML = boxes.map((b) =>  // draw a box with a label for each product found
    `<div class="scan-box" style="left:${b.box[0] * 100}%;top:${b.box[1] * 100}%;width:${(b.box[2] - b.box[0]) * 100}%;height:${(b.box[3] - b.box[1]) * 100}%"><span>${b.label} · ${Math.round(b.score * 100)}%</span></div>`).join('');
  if (msg.cat && !state.scan.live) state.scan.handOn = false;  // a product was just picked up
  state.scan.live = msg.cat || null;
  const found = cat && CATEGORIES.find((c) => c.id === cat);
  const where = msg.source === 'phone' ? 'Phone camera · ' : msg.source === 'laptop' ? 'Laptop camera · ' : '';
  document.querySelector('.scan-status').textContent = where + (msg.error ? 'Not available' : found ? `${found.name} found` : 'Searching…');
  const changed = status !== state.scan.status || msg.error !== state.scan.error || cat !== state.scan.cat;
  Object.assign(state.scan, { status, error: msg.error, cat });
  if (changed) renderScanResults();  // redraw the result card only when something changed
}
