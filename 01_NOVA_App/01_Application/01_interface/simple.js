// The simple store: one page of 8 products, one product page, one cart. These screens replace the
// detailed Figma ones of the same name in app.js.
// Each screen has: hint (help text in the footer), render() (its HTML), and sometimes enter() (runs when it opens)
// or frame() (runs on every camera picture).

// A big full-width button.
const big = (label, ic, action, o = {}) => btn(label, ic, { action, block: true, ...o });
// A centred card ("sheet") holding the given HTML.
const sheet = (body, width = 640) => `<div class="screen sheet-wrap"><div class="sheet" style="width:${width}px">${body}</div></div>`;

const SIMPLE_SCREENS = {
  // Sign in with the phone: lists the nearby phones found over Bluetooth.
  welcome: {
    hint: 'Point at your phone, then pinch',
    render() {
      // at most 4 named devices
      const devices = state.bt.devices.filter((d) => d.name).slice(0, 4);
      // live hand drawing, title, then one button per phone (or how to make the phone visible)
      return sheet(`<div class="hello-hand">${handCanvas('inset:0')}</div>
        <h1 class="t-display">Welcome to NOVA</h1><p class="sheet-lead">${devices.length ? 'Is this your phone? <b>Point</b> at it, then <b>pinch</b>.' : 'Let’s find your phone.'}</p>
        <div class="stack gap-12" style="width:100%">${devices.map((d) => `<button class="pick" data-focus data-action="choose:${d.address.replace(/:/g, '-')}" data-label="${d.name}">${icon('bluetooth')}<span>${d.name}</span>${icon('chevron')}</button>`).join('')
          || '<p class="sheet-lead">On your phone, open <b>Settings → Bluetooth</b> and <b>keep that page open</b>.<br>It will appear here in about 15 seconds.</p>'}</div>`);
    },
  },
  // Phone or face: Face ID only runs after this choice, so it does not slow the hand down before.
  how: {
    hint: 'Point at one, then pinch',
    render: () => sheet(`<div class="sheet-icon">${icon('shield')}</div><h1 class="t-display">How do you want to sign in?</h1>
      <div class="stack gap-12" style="width:100%">${big('With my phone', 'bluetooth', 'go:welcome')}${big('With my face', 'camera', 'go:face', { style: 'secondary' })}</div>`),
  },
  // Face ID sign-in: the face watcher signs the user in by itself.
  face: {
    hint: 'Look at the camera',
    render: () => sheet(`<div class="sheet-icon">${icon('camera')}</div><h1 class="t-display">Look at the camera</h1>
      <p class="sheet-lead">Keep your face in view for a moment.<br>Only a saved face can sign in; no picture is kept.</p>
      ${big('Use my phone instead', 'bluetooth', 'go:welcome', { style: 'secondary' })}`),
  },
  // Shown for a moment while signing in.
  signin: { hint: 'Signing in', render: () => sheet(`<h1 class="t-display">Signing you in…</h1><p class="sheet-lead">Hello ${(state.user || {}).name || ''}</p>`) },
  // "Session ready": an open palm starts; options to save the face and to turn on eye tracking.
  ready: {
    hint: 'Show an open palm',
    render: () => sheet(`<div class="hello-hand">${handCanvas('inset:0')}</div><h1 class="t-display">Show your open hand</h1><p class="sheet-lead">Hold it up to the camera to start.</p>${big('Start', 'palm', 'go:home', { id: 'start' })}${
      state.user && state.user.userId !== 'GUEST' && state.user.device !== 'Face ID' ? big('Save my face for next time', 'camera', 'face-enroll', { style: 'secondary' }) : ''}${
      state.gazeOn ? '' : big('Turn on eye tracking', 'search', 'go:gazeCal', { style: 'secondary' })}`),
    // holding an open palm for 0.6 s starts
    frame() {
      // not a palm: reset the timer
      if (state.pose !== 'palm') { state.palmSince = 0; return; }
      // remember when the palm appeared
      state.palmSince = state.palmSince || performance.now();
      // held long enough: go to Home
      if (performance.now() - state.palmSince > 600) { state.palmSince = 0; go('home'); }
    },
  },

  // Eye tracking calibration: explains it, then the dots run (features.js).
  gazeCal: {
    hint: 'Look at each dot',
    render: () => sheet(`<div class="sheet-icon">${icon('search')}</div><h1 class="t-display">Turn on eye tracking</h1>
      <p class="sheet-lead">A dot appears in 9 places. <b>Look at it</b> until it moves on, and keep your head still. It takes 15 seconds.<br>NOVA then sees which products you look at. Looking never selects anything.</p>
      ${big('Start', 'pinch', 'gaze-start')}${big('Not now', 'fist', 'back', { style: 'secondary', fist: true })}`),
  },
  // Gaze heatmap of Home.
  heatmap: {
    hint: 'Make a fist to go back',
    // Home exactly as it was (nothing can be selected), with the heat drawn over it by syncHeat
    render() {
      // nothing recorded yet
      if (!state.heat.length) return sheet(`<div class="sheet-icon">${icon('search')}</div><h1 class="t-display">No gaze recorded yet</h1><p class="sheet-lead">Turn on eye tracking, then look around the products on Home.</p>
        ${state.gazeOn ? '' : big('Turn on eye tracking', 'search', 'go:gazeCal')}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`);
      // the 3 products looked at longest
      const most = Object.entries(state.dwell).sort((a, b) => b[1] - a[1]).slice(0, 3);
      const title = `<div class="heat-title"><div><h1 class="t-title">Where you looked on Home</h1><p class="sheet-lead">${Math.round(state.gazeTime)} seconds of gaze${most.length ? ` · Most: ${most.map(([id, s]) => `${product(id).name} ${s.toFixed(1)} s`).join(', ')}` : ''}</p></div>
        ${btn('Back', 'fist', { action: 'back', style: 'secondary', size: 'md', fist: true })}</div>`;
      // Home's HTML with a new title, and product buttons turned into plain (not selectable) cards
      return SIMPLE_SCREENS.home.render().replace(/<h1 class="t-title">.*?<\/h1>/, title)
        .replace(/data-focus data-action="product:([^"]+)" data-label="[^"]*"/g, 'data-heat="$1"');  // seen, not selectable
    },
  },

  // Home: the 8 products, in the order the context service chose.
  home: {
    hint: 'Point at a product, then pinch',
    // count a new visit for the gaze heatmap
    enter() { newHomeVisit(); },
    // the greeting, order and reasons come from the context service
    render() {
      // during the comparison test (or before any context) use a fixed order
      const c = (!cmp.pid && state.context) || { greeting: 'What are you looking for?', order: PRODUCTS.map((p) => p.id), reasons: {} };
      // greeting, then one card per product: reason, 3D model, name, price
      return `<div class="screen stack gap-16"><h1 class="t-title">${plain(c.greeting)}</h1>
        <div class="shop">${c.order.map(product).filter(Boolean).map((p) => `<button class="item" data-focus data-action="product:${p.id}" data-label="${p.name}">${c.reasons[p.id] ? `<i>${plain(c.reasons[p.id])}</i>` : ''}${view3d(p.id)}<b>${p.name}</b><span>${egp(p.price)}</span></button>`).join('')}</div></div>`;
    },
  },

  // One product: big 3D model, details, buttons, and products that go with it.
  product: {
    hint: 'Pinch the product to turn it',
    render({ id }) {
      const p = product(id);
      // up to 2 products that go well with it (from the context service)
      const pair = ((state.context || {}).pairs?.[id] || []).slice(0, 2).map(product).filter(Boolean);
      return `<div class="screen one">
        <div class="viewer" data-model="${p.id}" data-focus data-action="rotate:${p.id}" data-label="3D view"><div class="floor"></div>
          ${view3d(p.id, 'position:absolute;inset:0;width:100%;height:100%', { big: true })}<div class="viewer-hint">${icon('pinch')}<span></span></div></div>
        <div class="stack gap-24" style="justify-content:center">
          <div class="stack gap-8"><h1 class="t-display">${p.name}</h1><p class="price">${egp(p.price)}</p></div>
          <p class="sheet-lead">${p.overview}</p>
          <div class="three">${p.specs.map(([k, v]) => `<div><span>${k}</span><b>${v}</b></div>`).join('')}</div>
          <div class="stack gap-12">${big('Add to cart', 'bag', `add:${p.id}`)}${TRYON.includes(p.id) ? big('Try it on', 'palm', `tryon:${p.id}`, { style: 'secondary' }) : ''}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}</div>
          <div class="mood-note">${moodNote(p.id)}</div>
          ${pair.length ? `<div class="pairs"><p>Goes well with</p>${pair.map((x) => `<button class="pair" data-focus data-action="product:${x.id}" data-label="${x.name}">${view3d(x.id)}<b>${x.name}</b></button>`).join('')}</div>` : ''}
        </div></div>`;
    },
    // tell the context service it was opened, and start reading the expression
    enter({ id }) { tellActivity('viewed', [id]); react(id); },
  },

  // CRUD: read the history the context service keeps, update what you think of a product, delete one or all
  myHistory: {
    hint: 'Point, then pinch',
    render() {
      // the user's history lists
      const h = (state.context || {}).history || {};
      // list name -> label shown
      const tags = { viewed: 'Opened', looked: 'Looked at', liked: 'Smiled at', disliked: 'Not for me', bought: 'Bought' };
      // products that appear in any list
      const ids = PRODUCTS.map((p) => p.id).filter((id) => Object.keys(tags).some((k) => (h[k] || []).includes(id)));
      // empty history
      if (!ids.length) return sheet(`<div class="sheet-icon">${icon('search')}</div><h1 class="t-display">No history yet</h1><p class="sheet-lead">Products you open, smile at or buy appear here.<br>They decide what Home shows you first.</p>${big('See products', 'pinch', 'home-reset')}`);
      // one line per product: tags, like / not for me, remove; then the side card
      return `<div class="screen one cart-page"><div class="stack gap-8"><h1 class="t-title">My history</h1>
        ${ids.map((id) => { const p = product(id); return `<div class="line">${view3d(id)}<b>${p.name}</b>
          <span class="tags">${Object.entries(tags).filter(([k]) => (h[k] || []).includes(id)).map(([, t]) => t).join(' · ')}</span>
          ${(h.liked || []).includes(id) ? btn('Not for me', '', { action: `rate:${id}:disliked`, style: 'secondary', size: 'md' }) : btn('I like it', '', { action: `rate:${id}:liked`, style: 'secondary', size: 'md' })}
          ${btn('Remove', '', { action: `forget:${id}`, style: 'secondary', size: 'md' })}</div>`; }).join('')}</div>
        <div class="sheet" style="align-self:start"><p class="sheet-lead">NOVA uses this to choose what to show you first. Remove anything you don’t want it to use.</p>
          ${big('See where you looked', 'search', 'go:heatmap', { style: 'secondary' })}${big('Clear my history', 'warning', 'go:clearHistory', { style: 'secondary' })}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}</div></div>`;
    },
  },
  // Asks before deleting the whole history.
  clearHistory: {
    hint: 'Pinch = yes · Fist = no',
    render: () => sheet(`<h1 class="t-display">Clear your history?</h1><p class="sheet-lead">NOVA forgets everything you opened, smiled at and bought.<br>This cannot be undone.</p>
      ${big('Yes, clear it', 'pinch', 'forget-all')}${big('No, go back', 'fist', 'back', { style: 'secondary', fist: true })}`),
  },

  // The cart.
  cart: {
    hint: 'Point, then pinch',
    render() {
      // [product id, quantity] pairs
      const lines = Object.entries(state.cart);
      // empty cart
      if (!lines.length) return sheet(`<div class="sheet-icon">${icon('bag')}</div><h1 class="t-display">Your cart is empty</h1>${big('See products', 'pinch', 'home-reset')}`);
      // one line per product with − / + buttons, then the total and Order now
      return `<div class="screen one cart-page"><div class="stack gap-8"><h1 class="t-title">Your cart</h1>
        ${lines.map(([id, q]) => { const p = product(id); return `<div class="line">${view3d(id)}<b>${p.name}</b>
          <button class="step-btn" data-focus data-action="qty:${id}:-1" data-label="One less ${p.name}">−</button><strong>${q}</strong><button class="step-btn" data-focus data-action="qty:${id}:1" data-label="One more ${p.name}">+</button>
          <em>${egp(p.price * q)}</em></div>`; }).join('')}</div>
        <div class="sheet" style="align-self:start"><p class="sheet-lead">Total</p><p class="price" style="font-size:44px;line-height:50px">${egp(cartTotal())}</p>
          ${big('Order now', 'check', 'go:confirmOrder')}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}</div></div>`;
    },
    // the "just added" note is no longer needed
    enter() { state.justAdded = false; },
  },
  // Asks before placing the order.
  confirmOrder: {
    hint: 'Pinch = yes · Fist = no',
    render: () => sheet(`<h1 class="t-display">Place your order?</h1><p class="price" style="font-size:44px;line-height:50px">${egp(cartTotal())}</p><p class="sheet-lead">This is a demo. You will not pay anything.</p>
      ${big('Yes, order', 'pinch', 'place-order')}${big('No, go back', 'fist', 'back', { style: 'secondary', fist: true })}`),
  },
  // Order done.
  success: {
    hint: 'Pinch to go home',
    render: () => sheet(`<div class="sheet-icon ok">${icon('check')}</div><h1 class="t-display">Thank you!</h1><p class="sheet-lead">Your demo order is done.</p>${big('Back to products', 'pinch', 'home-reset')}`),
  },

  // Choose girl / boy / neutral style.
  style: {
    hint: 'Point at a style, then pinch',
    render() {
      // the product shown on each style card
      const look = { girls: 'watch', boys: 'mouse', neutral: 'headphones' };
      // the first time it asks "girl or boy?", later "pick your style"
      return `<div class="screen stack gap-24" style="justify-content:center;align-items:center"><h1 class="t-display">${state.started ? 'Pick your style' : 'Are you a girl or a boy?'}</h1>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:24px;width:1120px">${Object.entries(THEMES).map(([k, name]) => `<button class="look" data-look="${k}" data-focus data-action="theme:${k}" data-label="${name}">${view3d(look[k], 'width:260px;height:240px')}<span class="look-name">${name}</span></button>`).join('')}</div></div>`;
    },
  },

  // AR: the 3D product on your own hand, over the live camera picture
  tryon: {
    hint: 'Move your hand · Point and pinch to choose',
    render({ id }) {
      // this product and the other try-on product
      const p = product(id), other = product(TRYON.find((k) => k !== id));
      // camera picture with the 3D model on top, and a side card with buttons
      return `<div class="screen stack gap-16"><h1 class="t-title">Try on the ${p.name}</h1>
        <div style="display:grid;grid-template-columns:808px 1fr;gap:24px">
          <div class="scan tryon-view"><img class="scan-view" alt=""><div class="scan-wait">${icon('camera')}<p>Starting the camera…</p></div>
            <canvas class="p3d tryon-model" data-model="${id}" data-ar></canvas>
            <div class="chip-night tryon-status" style="position:absolute;left:24px;top:24px">${TRYON_TIP[id]}</div></div>
          <div class="sheet" style="align-self:start"><h2 class="t-title">${p.name}</h2><p class="price">${egp(p.price)}</p>
            <p class="sheet-lead">Move and turn your hand: the ${p.name} moves with it. Nothing is recorded.</p>
            ${big('Add to cart', 'bag', `add:${id}`)}${big(`Try the ${other.name}`, 'palm', `tryon:${other.id}`, { style: 'secondary' })}${big('Back', 'fist', 'back', { style: 'secondary' })}</div></div></div>`;
    },
  },

  // "Show me a product": the camera picture with YOLO's boxes, and the result card.
  camera: {
    hint: 'Hold a product up to the camera',
    render: () => `<div class="screen stack gap-16"><h1 class="t-title">Show me a product</h1>
      <div style="display:grid;grid-template-columns:800px 1fr;gap:24px">
        <div class="scan"><img class="scan-view" alt=""><div class="scan-wait">${icon('camera')}<p>Starting the camera…</p></div><div class="scan-boxes"></div>
          <div class="scan-guide"></div><div class="chip-night scan-status" style="position:absolute;left:24px;top:24px">Searching…</div><div class="scan-hand"></div></div>
        <div class="sheet scan-results" style="align-self:start"></div></div></div>`,
    // nothing found yet
    enter() { state.scan = { status: 'starting', cat: null, handOn: false }; },
  },
};

// What the camera found: one product, one button.
function renderScanResults() {
  const box = document.querySelector('.scan-results');
  // not on the camera page
  if (!box) return;
  const { status, error, cat } = state.scan, p = product(cat);
  // an error, the found product with an Open button, or a hint
  const body = status === 'error' ? `<h2 class="t-headline">The camera is not available</h2><p class="sheet-lead">${error}</p>`
    : p ? `${view3d(p.id, 'width:220px;height:190px')}<h2 class="t-title">${p.name}!</h2><p class="price">${egp(p.price)}</p>${big('Open', 'pinch', `product:${p.id}`)}<p class="sheet-lead">Or draw a circle in the air with it.</p>`
      : `<h2 class="t-headline">Hold it inside the square</h2><p class="sheet-lead">Keep it still for a moment.</p>`;
  box.innerHTML = `${body}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`;
  // highlight the first button if nothing is highlighted
  if (!focused || !document.contains(focused)) setFocus(box.querySelector('[data-focus]'), true);
}

// The top bar: logo, camera / hand status, and the menu.
function renderHeader() {
  const on = state.camera === 'on', hand = state.hand === 'tracked', first = !state.started;
  // [class, icon, text] of the status pill
  const pill = !on ? ['', 'camera-off', 'Camera off'] : hand ? ['live', 'palm', 'I see your hand'] : ['warn', 'palm', 'Show your hand'];
  // one menu button (marked "current" on its own page)
  const item = (label, ic, action) => `<button class="nav-item${action === `go:${state.route}` ? ' current' : ''}" data-focus data-action="${action}" data-label="${label}">${ic}${label}</button>`;
  // Redrawing replaces the header buttons, so a highlighted one is found again and stays highlighted.
  const keep = focused && focused.closest('header') && focused.dataset.action;
  // the menu is hidden before the store starts
  document.querySelector('header').innerHTML = `<div class="glass-bar"><div class="logo"><img src="assets/logo-mark.svg" alt=""><b>NOVA</b></div>
    <div class="status-pill ${pill[0]}"><span class="tile">${icon(pill[1])}<span class="dot"></span></span><div><b>${pill[2]}</b>${on && state.user && state.mood ? `<small>You look ${MOODS[state.mood]}</small>` : on ? '<small>Video is not recorded</small>' : ''}</div></div><div class="spacer"></div>
    ${first ? '' : `${item('Products', icon('menu'), 'go:home')}${item('Camera', icon('camera'), 'camera:any')}${item('Style', '<span class="style-dot"></span>', 'go:style')}${item('History', icon('search'), 'go:myHistory')}<button class="btn secondary md" data-focus data-action="go:cart" data-label="Cart">${icon('bag')}Cart (${cartCount()})</button>`}</div>`;
  // highlight the same button again
  if (keep) { focused = document.querySelector(`header [data-action="${keep}"]`); focused?.classList.add('is-focused'); }
}

// The bottom bar: the four gestures, the current one lit up.
function renderGuide() {
  const on = state.camera === 'on';
  // the control object is in the hand: show its four moves instead
  if (on && state.control) {
    document.querySelector('footer').innerHTML = `<div class="guide"><span class="stick"><i></i></span>${[['up', '↑', 'next'], ['down', '↓', 'previous'], ['right', '→', 'select'], ['left', '←', 'go back']].map(([k, arrow, does]) =>
      `<div class="guide-key${state.controlMove === k ? ' active' : ''}"><span class="tile" style="font-size:24px">${arrow}</span><p><b>${k[0].toUpperCase() + k.slice(1)}</b> = ${does}</p></div>`).join('')}</div>`;
    return;
  }
  // point / pinch / swipe / fist (greyed out without the camera)
  document.querySelector('footer').innerHTML = `<div class="guide${on ? '' : ' inactive'}">${[['point', 'Point', 'choose'], ['pinch', 'Pinch', 'open'], ['palm', 'Swipe', 'move'], ['fist', 'Fist', 'go back']].map(([k, name, does]) =>
    `<div class="guide-key${on && state.pose === k ? ' active' : ''}" data-pose="${k}"><span class="tile">${icon(k)}</span><p><b>${name}</b> = ${does}</p></div>`).join('')}</div>`;
}
