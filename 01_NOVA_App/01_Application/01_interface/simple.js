// The simple store: the products in sections, one product page, one cart. These screens replace the
// detailed Figma ones of the same name in app.js.
// Each screen has: hint (help text in the footer), render() (its HTML), and sometimes enter() (runs when it opens)
// or frame() (runs on every camera picture).

// A big full-width button.
const big = (label, ic, action, o = {}) => btn(label, ic, { action, block: true, ...o });
// The ring on the camera picture: 8 arcs that light up while the product passes them (Ring in smart_finder.py).
const RING = Array.from({ length: 8 }, (_, i) => {
  // a point on the circle, for part k
  const at = (k) => { const a = (k / 8) * 2 * Math.PI; return `${(30 * Math.cos(a)).toFixed(2)} ${(30 * Math.sin(a)).toFixed(2)}`; };
  return `<path d="M ${at(i + 0.08)} A 30 30 0 0 1 ${at(i + 0.92)}"/>`;  // one arc, with a small gap at both ends
}).join('');  // all arcs in one text
const PER_PAGE = 9;  // products on one page of Home
// The products of the comparison test, always the same ones in the same order.
const CMP_PRODUCTS = ['phone', 'laptop', 'mouse', 'watch', 'tv', 'headphones', 'charger', 'cable', 'tablet'];
// One product on Home: the reason it is suggested, its 3D model, name and price.
const homeCard = (p, why) => `<button class="item" data-focus data-action="product:${p.id}" data-label="${p.name}">${why ? `<i>${plain(why)}</i>` : ''}${view3d(p.id)}<b>${p.brand !== 'NOVA' ? `${p.brand} ` : ''}${p.name}</b><span>${p.stock ? egp(p.price) : 'Sold out'}</span></button>`;
// A centred card ("sheet") holding the given HTML.
const sheet = (body, width = 640) => `<div class="screen sheet-wrap"><div class="sheet" style="width:${width}px">${body}</div></div>`;

const SIMPLE_SCREENS = {  // the screens by their names
  // Sign in with the phone: lists the nearby phones found over Bluetooth.
  welcome: {
    hint: 'Point at your phone, then pinch',  // the text at the bottom
    render() {  // draws the page
      // at most 4 named devices
      const devices = state.bt.devices.filter((d) => d.name).slice(0, 4);
      // live hand drawing, title, then one button per phone (or how to make the phone visible)
      return sheet(`<div class="hello-hand">${handCanvas('inset:0')}</div>
        <h1 class="t-display">${state.params.fresh ? 'Make a new account' : 'Welcome to NOVA'}</h1><p class="sheet-lead">${devices.length ? 'Is this your phone? <b>Point</b> at it, then <b>pinch</b>.' : 'Let’s find your phone.'}</p>
        <div class="stack gap-12" style="width:100%">${devices.map((d) => `<button class="pick" data-focus data-action="choose:${d.address.replace(/:/g, '-')}" data-label="${d.name}">${icon('bluetooth')}<span>${d.name}</span><em class="tag${d.userId ? '' : ' new'}">${d.userId ? 'Sign in' : 'New account'}</em>${icon('chevron')}</button>`).join('')
          // what to do when no phone is found
          || `<ol class="how-to"><li>On your phone, open <b>Settings → Bluetooth</b> and turn it on.</li><li><b>Keep that page open</b>, so other devices can see the phone.</li><li>Its name appears here in about 15 seconds. Nothing has to be paired.</li></ol>`}</div>${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`);
    },
  },
  // Phone or face: Face ID only runs after this choice, so it does not slow the hand down before.
  how: {
    hint: 'Point at one, then pinch',  // the text at the bottom
    // the title and two choices
    render: () => sheet(`<div class="sheet-icon">${icon('shield')}</div><h1 class="t-display">Welcome to NOVA</h1><p class="sheet-lead">New here? Make an account with your phone. Been here before? Sign in.</p>
      <div class="stack gap-12" style="width:100%">${big('Make a new account', 'check', 'fresh')}${big('Sign in with my phone', 'bluetooth', 'go:welcome', { style: 'secondary' })}${big('Sign in with my face', 'camera', 'go:face', { style: 'secondary' })}${big('Continue as a guest', 'palm', 'guest', { style: 'secondary' })}</div>`),
  },

  // a phone NOVA has not met: the account gets the phone's name, and the phone is its key from now on
  newAccount: {
    hint: 'Pinch to make the account',  // the name comes from the phone: nothing is typed
    render: ({ address }) => {  // draws the page
      // the phone that was chosen
      const d = state.bt.devices.find((x) => x.address === address.replace(/-/g, ':')) || { name: 'Your phone' };
      // the title, the name and two buttons
      return sheet(`<div class="sheet-icon">${icon('bluetooth')}</div><h1 class="t-display">Your new account</h1>
        <div class="name-box">${plain(state.newName) || plain(d.name)}</div>
        <p class="sheet-lead">The name comes from <b>${plain(d.name)}</b>, which opens your account from now on. No password is needed.</p>
        ${big('Make my account', 'check', `choose:${address}`)}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`);
    },
    enter({ address }) {  // runs when the page opens
      const d = state.bt.devices.find((x) => x.address === address.replace(/-/g, ':'));  // the phone that was chosen
      state.newName = plain(d ? d.name.split(/['’]s /)[0] : '').slice(0, 20);  // "Omar's phone" -> Omar
    },
  },
  // Face ID sign-in: the face watcher signs the user in by itself.
  face: {
    hint: 'Look at the camera',  // the text at the bottom
    // the title and the text
    render: () => sheet(`<div class="sheet-icon">${icon('camera')}</div><h1 class="t-display">Look at the camera</h1>
      <p class="sheet-lead">Keep your face in view for a moment.<br>Only a saved face can sign in; no picture is kept.</p>
      ${big('Use my phone instead', 'bluetooth', 'go:welcome', { style: 'secondary' })}`),
  },
  // Shown for a moment while signing in.
  signin: { hint: 'Signing in', render: () => sheet(`<h1 class="t-display">Signing you in…</h1><p class="sheet-lead">Hello ${(state.user || {}).name || ''}</p>`) },
  // "Session ready": an open palm starts; options to save the face and to turn on eye tracking.
  ready: {
    hint: 'Show an open palm',  // the text at the bottom
    // the hand, the title and the start button
    render: () => sheet(`<div class="hello-hand">${handCanvas('inset:0')}</div><h1 class="t-display">Show your open hand</h1><p class="sheet-lead">Hold it up to the camera to start.</p>${big('Start', 'palm', 'begin', { id: 'start' })}${
      // save the face, only with an account and not after Face ID
      state.user && state.user.userId !== 'GUEST' && state.user.device !== 'Face ID' ? big('Save my face for next time', 'camera', 'face-enroll', { style: 'secondary' }) : ''}${
      // say that NOVA notices what you look at
      state.gazeOn ? '<p class="small-note">NOVA notices which products you look at and shows you more like them. It stays on this laptop, and you can stop it in History.</p>' : ''}`),
    // holding an open palm for 0.6 s starts
    frame() {
      // not a palm: reset the timer
      if (state.pose !== 'palm') { state.palmSince = 0; return; }
      // remember when the palm appeared
      state.palmSince = state.palmSince || performance.now();
      // held long enough: go to Home
      if (performance.now() - state.palmSince > 600) { state.palmSince = 0; begin(); }
    },
  },

  // The eyes follow a dot (features.js). It starts by itself after a moment.
  gazeCal: {
    hint: 'Follow the dot with your eyes',  // the text at the bottom
    // the dot starts after 2.6 seconds
    enter() { state.dotsAt = performance.now(); setTimeout(() => state.route === 'gazeCal' && calibrateGaze(), 2600); },
    // the title and the text
    render: () => sheet(`<div class="sheet-icon">${icon('search')}</div><h1 class="t-display">Follow the dot with your eyes</h1>
      <p class="sheet-lead">Put your hand down and keep your head still. It takes 12 seconds.<br>NOVA then sees which products you look at.</p>
      ${big('Skip', 'fist', 'skip-dots', { style: 'secondary', fist: true })}`),
  },
  // Gaze heatmap of Home.
  heatmap: {
    hint: 'Make a fist to go back',  // the text at the bottom
    // Home exactly as it was (nothing can be selected), with the heat drawn over it by syncHeat
    render() {
      // nothing recorded yet
      if (!state.heat.length) return sheet(`<div class="sheet-icon">${icon('search')}</div><h1 class="t-display">Nothing here yet</h1><p class="sheet-lead">${state.gazeOn ? (state.gazeReady ? 'Look around the products on Home, then come back.' : 'First follow a dot with your eyes, so NOVA knows where you look.') : 'You asked NOVA not to notice where you look.'}</p>
        ${state.gazeOn ? (state.gazeReady ? big('See products', 'pinch', 'home-reset') : big('Follow the dot', 'search', 'go:gazeCal')) : big('Notice it again', 'search', 'notices:on')}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`);
      // the 3 products looked at longest
      const most = Object.entries(state.dwell).sort((a, b) => b[1] - a[1]).slice(0, 3);
      // the title and the three products
      const title = `<div class="heat-title"><div><h1 class="t-title">What caught your eye</h1><p class="sheet-lead">${Math.round(state.gazeTime)} seconds on Home${most.length ? ` · Most: ${most.map(([id, s]) => `${product(id).name} ${s.toFixed(1)} s`).join(', ')}` : ''}</p></div>
        ${btn('Back', 'fist', { action: 'back', style: 'secondary', size: 'md', fist: true })}</div>`;
      // Home's HTML with a new title, and product buttons turned into plain (not selectable) cards
      return SIMPLE_SCREENS.home.render({ heat: true }).replace(/<h1 class="t-title">.*?<\/h1>/, title)
        .replace(/data-focus data-action="product:([^"]+)" data-label="[^"]*"/g, 'data-heat="$1"');  // seen, not selectable
    },
  },

  // Home: the products, in the order the context service chose.
  home: {
    hint: 'Point at a product, then pinch',  // the text at the bottom
    // count a new visit for the gaze heatmap
    enter() { newHomeVisit(); },
    // the greeting, order and reasons come from the context service
    render({ heat } = {}) {
      // order and reasons from the context service; plain catalogue order without it, or during the comparison test
      const c = (!cmp.pid && state.context) || { greeting: 'What are you looking for?', order: [], reasons: {} };
      // the comparison test always shows the same page
      if (cmp.pid) return `<div class="screen stack gap-16"><h1 class="t-title">${c.greeting}</h1><div class="shop">${CMP_PRODUCTS.map(product).filter(Boolean).map((p) => homeCard(p)).join('')}</div></div>`;
      const all = [...new Set([...c.order, ...PRODUCTS.map((p) => p.id)])].map(product).filter(Boolean);  // a new product is there before the context service knows it
      if (!SECTIONS.includes(state.section)) state.section = null;  // the section does not exist any more
      // the products of this section, and the number of pages
      const list = all.filter((p) => !state.section || sectionOf(p) === state.section), pages = Math.ceil(list.length / PER_PAGE) || 1;
      state.page = Math.min(Math.max(state.page || 0, 0), pages - 1);  // stay between the first and the last page
      // one small button
      const chip = (label, action, on) => `<button class="chip${on ? ' on' : ''}" data-focus data-action="${action}" data-label="${label}">${label}</button>`;
      // the sections, and arrows when there is more than one page
      const bar = heat ? '' : `<div class="sections">${chip('All', 'section:all', !state.section)}${SECTIONS.map((s) => chip(s, `section:${s}`, s === state.section)).join('')}<span class="spacer"></span>
        ${pages > 1 ? `${state.page ? chip('← Back', 'page:-1') : ''}<b>${state.page + 1} / ${pages}</b>${state.page < pages - 1 ? chip('More →', 'page:1') : ''}` : ''}</div>`;
      // the greeting, what NOVA understood about the last product, and the products
      return `<div class="screen stack gap-16"><div class="row home-top"><h1 class="t-title">${plain(c.greeting)}</h1>${heat ? '' : verdictNote()}</div>${bar}
        <div class="shop with-sections">${list.slice(state.page * PER_PAGE, (state.page + 1) * PER_PAGE).map((p) => homeCard(p, c.reasons[p.id])).join('')}</div></div>`;
    },
  },

  // One product: big 3D model, details, buttons, and products that go with it.
  product: {
    hint: 'Pinch the product to turn it',  // the text at the bottom
    render({ id }) {  // draws the page
      const p = product(id);  // the product
      // up to 2 products that go well with it (from the context service)
      const pair = ((state.context || {}).pairs?.[id] || []).slice(0, 2).map(product).filter(Boolean);
      // the 3D model on the left and the rest on the right
      return `<div class="screen one">
        <div class="viewer" data-model="${p.id}" data-focus data-action="rotate:${p.id}" data-label="3D view"><div class="floor"></div>
          ${view3d(p.id, 'position:absolute;inset:0;width:100%;height:100%', { big: true })}<div class="viewer-hint">${icon('pinch')}<span></span></div></div>
        <div class="stack gap-24" style="justify-content:center">
          <div class="stack gap-8">${p.brand !== 'NOVA' ? `<p class="brand-line">${p.brand}</p>` : ''}<h1 class="t-display">${p.name}</h1><p class="price">${egp(p.price)}</p>
            <p class="stock${p.stock > 3 ? '' : ' low'}">${p.stock > 3 ? 'In stock' : p.stock ? `Only ${p.stock} left` : 'Sold out'}</p></div>
          <p class="sheet-lead">${p.overview}</p>
          <div class="three">${p.specs.map(([k, v]) => `<div><span>${k}</span><b>${v}</b></div>`).join('')}</div>
          <div class="stack gap-12">${p.stock ? big('Add to cart', 'bag', `add:${p.id}`) : ''}${canTry(p) ? big(p.kind in HELD ? 'See it in your hand' : 'Try it on', 'palm', `tryon:${p.id}`, { style: 'secondary' }) : ''}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}</div>
          <div class="mood-note">${moodNote(p.id)}</div>
          ${pair.length ? `<div class="pairs"><p>Goes well with</p>${pair.map((x) => `<button class="pair" data-focus data-action="product:${x.id}" data-label="${x.name}">${view3d(x.id)}<b>${x.name}</b></button>`).join('')}</div>` : ''}
        </div></div>`;
    },
    // tell the context service it was opened, and start watching how the person feels about it
    enter({ id }) { tellActivity('viewed', [id]); startVisit(id); },
  },

  // CRUD: read the history the context service keeps, update what you think of a product, delete one or all
  myHistory: {
    hint: 'Point, then pinch',  // the text at the bottom
    render() {  // draws the page
      // the user's history lists
      const h = (state.context || {}).history || {};
      // list name -> label shown
      const tags = { viewed: 'Opened', looked: 'Looked at', liked: 'Smiled at', disliked: 'Not for me', bought: 'Bought' };
      // products that appear in any list
      const ids = PRODUCTS.map((p) => p.id).filter((id) => Object.keys(tags).some((k) => (h[k] || []).includes(id))).slice(0, PER_PAGE);
      // empty history
      if (!ids.length) return sheet(`<div class="sheet-icon">${icon('search')}</div><h1 class="t-display">No history yet</h1><p class="sheet-lead">Products you open, smile at or buy appear here.<br>They decide what Home shows you first.</p>${big('See products', 'pinch', 'home-reset')}${big('My orders', 'bag', 'go:orders', { style: 'secondary' })}`);
      // one line per product: tags, like / not for me, remove; then the side card
      return `<div class="screen one cart-page"><div class="stack gap-8"><h1 class="t-title">My history</h1>
        ${ids.map((id) => { const p = product(id); return `<div class="line">${view3d(id)}<b>${p.name}</b>
          <span class="tags">${Object.entries(tags).filter(([k]) => (h[k] || []).includes(id)).map(([, t]) => t).join(' · ')}</span>
          ${(h.liked || []).includes(id) ? btn('Not for me', '', { action: `rate:${id}:disliked`, style: 'secondary', size: 'md' }) : btn('I like it', '', { action: `rate:${id}:liked`, style: 'secondary', size: 'md' })}
          ${btn('Remove', '', { action: `forget:${id}`, style: 'secondary', size: 'md' })}</div>`; }).join('')}</div>
        <div class="sheet" style="align-self:start"><p class="sheet-lead">NOVA uses this to choose what to show you first. Remove anything you don’t want it to use.</p>
          ${big('My orders', 'bag', 'go:orders')}${big('What caught your eye', 'search', 'go:heatmap', { style: 'secondary' })}${big(state.gazeOn ? 'Stop noticing where I look' : 'Notice where I look', 'search', `notices:${state.gazeOn ? 'off' : 'on'}`, { style: 'secondary' })}${big('Clear my history', 'warning', 'go:clearHistory', { style: 'secondary' })}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}</div></div>`;
    },
  },
  // Asks before deleting the whole history.
  clearHistory: {
    hint: 'Pinch = yes · Fist = no',  // the text at the bottom
    // the question and two buttons
    render: () => sheet(`<h1 class="t-display">Clear your history?</h1><p class="sheet-lead">NOVA forgets everything you opened, smiled at and bought.<br>This cannot be undone.</p>
      ${big('Yes, clear it', 'pinch', 'forget-all')}${big('No, go back', 'fist', 'back', { style: 'secondary', fist: true })}`),
  },

  // The cart.
  cart: {
    hint: 'Point, then pinch',  // the text at the bottom
    render() {  // draws the page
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
    hint: 'Pinch = yes · Fist = no',  // the text at the bottom
    // the question, the price and two buttons
    render: () => sheet(`<h1 class="t-display">Place your order?</h1><p class="price" style="font-size:44px;line-height:50px">${egp(cartTotal())}</p><p class="sheet-lead">This is a demo. You will not pay anything.</p>
      ${big('Yes, order', 'pinch', 'place-order')}${big('No, go back', 'fist', 'back', { style: 'secondary', fist: true })}`),
  },
  // Order done.
  success: {
    hint: 'Pinch to go home',  // the text at the bottom
    // the title and the number of the order
    render: () => sheet(`<div class="sheet-icon ok">${icon('check')}</div><h1 class="t-display">Thank you!</h1><p class="sheet-lead">${state.lastOrder && state.lastOrder.number ? `Your demo order number is <b>${state.lastOrder.number}</b>.` : 'Your demo order is done.'}</p>
      ${big('Back to products', 'pinch', 'home-reset')}${cmp.pid ? '' : big('My orders', 'bag', 'go:orders', { style: 'secondary' })}`),
  },

  // the orders of this person, newest first
  orders: {
    hint: 'Make a fist to go back',  // the text at the bottom
    render() {  // draws the page
      const list = state.orders;  // the orders that were loaded
      // they are not here yet
      if (!list) return sheet('<h1 class="t-display">My orders</h1><p class="sheet-lead">Loading…</p>');
      // there are none
      if (!list.length) return sheet(`<div class="sheet-icon">${icon('bag')}</div><h1 class="t-display">No orders yet</h1>${big('See products', 'pinch', 'home-reset')}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`);
      // one line for each order
      return `<div class="screen one cart-page"><div class="stack gap-8"><h1 class="t-title">My orders</h1>
        ${list.map((o) => `<div class="line order"><b>Order ${o.number}</b><span class="tags">${o.lines.map((l) => `${l.quantity} × ${l.name}`).join(', ')}</span><span class="tags">${o.made}</span><em>${egp(o.total)}</em></div>`).join('')}</div>
        <div class="sheet" style="align-self:start"><p class="sheet-lead">These are demo orders. Nothing was paid, and nothing will be delivered.</p>${big('See products', 'pinch', 'home-reset')}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}</div></div>`;
    },
    enter() {  // runs when the page opens
      state.orders = null;  // forget the old list
      // ask the store, then draw the page again
      shop('GET', `orders?user=${encodeURIComponent(buyer())}`).then((list) => { state.orders = list; if (state.route === 'orders') render(); }, (err) => toast('warning', 'warning', 'My orders', plain(err.message)));
    },
  },

  // Female, male, or prefer not to say: it only changes the colors and what is suggested first.
  style: {
    hint: 'Point at a style, then pinch',  // the text at the bottom
    render() {  // draws the page
      // the product shown on each style card
      const look = { girls: 'watch', boys: 'mouse', neutral: 'headphones' };
      // the title and one card for each style
      return `<div class="screen stack gap-24" style="justify-content:center;align-items:center"><h1 class="t-display">${state.started ? 'Pick your style' : 'What is your gender?'}</h1><p class="sheet-lead">It only changes the colors and which products come first.${hasAccount() ? ' Your account keeps it, so you are asked only once.' : ''}</p>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:24px;width:1120px">${Object.entries(THEMES).map(([k, name]) => `<button class="look" data-look="${k}" data-focus data-action="theme:${k}" data-label="${name}">${view3d(look[k], 'width:260px;height:240px')}<span class="look-name">${name}</span></button>`).join('')}</div></div>`;
    },
  },

  // AR: the 3D product on your own hand, over the live camera picture
  tryon: {
    hint: 'Move your hand · Point and pinch to choose',  // the text at the bottom
    render({ id }) {  // draws the page
      // this product and the other try-on product
      const p = product(id), tryable = PRODUCTS.filter(canTry), other = tryable[(tryable.indexOf(p) + 1) % tryable.length];
      // camera picture with the 3D model on top, and a side card with buttons
      return `<div class="screen stack gap-16"><h1 class="t-title">${p.kind in HELD ? `${p.name} in your hand` : `Try on the ${p.name}`}</h1>
        <div style="display:grid;grid-template-columns:808px 1fr;gap:24px">
          <div class="scan tryon-view"><img class="scan-view" alt=""><div class="scan-wait">${icon('camera')}<p>Starting the camera…</p></div>
            <canvas class="p3d tryon-model" data-model="${id}" data-ar></canvas>
            <div class="chip-night tryon-status" style="position:absolute;left:24px;top:24px">${tipFor(p)}</div></div>
          <div class="sheet" style="align-self:start"><h2 class="t-title">${p.name}</h2><p class="price">${egp(p.price)}</p>
            <p class="sheet-lead">${p.kind === 'headphones' ? 'Turn your head' : 'Move and turn your hand'}: the ${p.name} moves with it.${p.kind in HELD ? ' It is shown at its real size.' : ''} Nothing is recorded.</p>
            ${big('Add to cart', 'bag', `add:${id}`)}${other !== p ? big(`Try the ${other.name}`, 'palm', `tryon:${other.id}`, { style: 'secondary' }) : ''}${big('Back', 'fist', 'back', { style: 'secondary' })}</div></div></div>`;
    },
  },

  // "Show me a product": the camera picture with YOLO's boxes, and the result card.
  camera: {
    hint: 'Hold a device up to the camera',  // the text at the bottom
    // the camera picture and the result next to it
    render: () => `<div class="screen stack gap-16"><h1 class="t-title">Show me a device</h1>
      <div style="display:grid;grid-template-columns:800px 1fr;gap:24px">
        <div class="scan"><img class="scan-view" alt=""><div class="scan-wait">${icon('camera')}<p>Starting the camera…</p></div>
          <div class="scan-guide"></div><div class="held-box"><span></span></div><svg class="scan-ring" viewBox="-50 -50 100 100" aria-hidden="true">${RING}<circle class="dot" r="3.5"/></svg><div class="chip-night scan-status" style="position:absolute;left:24px;top:24px">Searching…</div><div class="scan-hand"></div></div>
        <div class="sheet scan-results" style="align-self:start"></div></div></div>`,
    // nothing found yet
    enter() { state.scan = { status: 'starting', cat: null, answer: null, handOn: false }; },  // start a new search
  },
};

// What the camera found: one product, one button.
function renderScanResults() {
  const box = document.querySelector('.scan-results');  // the place for the result
  // not on the camera page
  if (!box) return;
  const { status, error, answer, slow } = state.scan, kind = answer && KINDS[answer.kind];  // what the camera found
  // the products of this kind, and the best one
  const found = kind ? answer.products.map(product).filter(Boolean) : [], p = found[0];
  // the camera does not work
  const body = status === 'error' ? `<h2 class="t-headline">The camera is not available</h2><p class="sheet-lead">${error}</p>`
    // we sell it: show the product
    : p ? `${view3d(p.id, 'width:220px;height:190px')}<h2 class="t-title">${p.name}!</h2><p class="price">${egp(p.price)}</p>${big('Open', 'pinch', `product:${p.id}`)}
        ${found.length > 1 ? big(`See all (${found.length})`, 'menu', `kind:${sectionOf(p)}`, { style: 'secondary' }) : ''}<p class="sheet-lead"><b>Shortcut:</b> move it once around the ring on the picture, and its page opens.</p>`
      // a device that we do not sell
      : kind ? `<h2 class="t-title">This is a ${kind.name.toLowerCase()}</h2><p class="sheet-lead">We do not sell this kind of device yet.</p>${big('See our products', 'menu', 'home-reset')}`
        // something that is not a device
        : answer ? `<h2 class="t-title">This is ${answer.thing}</h2><p class="sheet-lead">I only know electronics. Show me a device.</p>`
          // not sure yet
          : slow ? `<h2 class="t-headline">Move it closer, or turn it a little</h2><p class="sheet-lead">I want to be sure before I answer.</p>`
            // nothing is held up
            : `<h2 class="t-headline">Hold it inside the square</h2><p class="sheet-lead">Any phone, watch, headphones or other device. It does not have to be one of ours.</p>`;
  // the result and the back button
  box.innerHTML = `${body}${big('Back', 'fist', 'back', { style: 'secondary', fist: true })}`;
  // highlight the first button if nothing is highlighted
  if (!focused || !document.contains(focused)) setFocus(box.querySelector('[data-focus]'), true);
}

// The top bar: logo, camera / hand status, and the menu.
function renderHeader() {
  // the camera, the hand, and if the store is not started yet
  const on = state.camera === 'on', hand = state.hand === 'tracked', first = !state.started;
  // [class, icon, text] of the status pill
  const pill = !on ? ['', 'camera-off', 'Camera off'] : hand ? ['live', 'palm', 'I see your hand'] : ['warn', 'palm', 'Show your hand'];
  // on Home and product pages: a face that shows what the camera sees now
  const face = on && state.user && !cmp.pid && state.face && MOOD_PAGES.includes(state.route) ? `<div class="face-now ${state.face}">${moodFace(state.face)}<b>${MOODS[state.face]}</b></div>` : '';
  // one menu button (marked "current" on its own page)
  const item = (label, ic, action) => `<button class="nav-item${action === `go:${state.route}` ? ' current' : ''}" data-focus data-action="${action}" data-label="${label}">${ic}${label}</button>`;
  // Redrawing replaces the header buttons, so a highlighted one is found again and stays highlighted.
  const keep = focused && focused.closest('header') && focused.dataset.action;
  // the menu is hidden before the store starts
  document.querySelector('header').innerHTML = `<div class="glass-bar"><div class="logo"><img src="assets/logo-mark.svg" alt=""><b>NOVA</b></div>
    <div class="status-pill ${pill[0]}"><span class="tile">${icon(pill[1])}<span class="dot"></span></span><div><b>${pill[2]}</b>${on ? '<small>Video is not recorded</small>' : ''}</div></div>${face}<div class="spacer"></div>
    ${first ? '' : `${item('Products', icon('menu'), 'go:home')}${item('Camera', icon('camera'), 'camera:any')}${state.gender ? '' : item('Style', '<span class="style-dot"></span>', 'go:style')}${item('History', icon('search'), 'go:myHistory')}<button class="btn secondary md" data-focus data-action="go:cart" data-label="Cart">${icon('bag')}Cart (${cartCount()})</button>`}</div>`;
  // highlight the same button again
  if (keep) { focused = document.querySelector(`header [data-action="${keep}"]`); focused?.classList.add('is-focused'); }
}

// The bottom bar: the four gestures, the current one lit up.
function renderGuide() {
  const on = state.camera === 'on';  // does the camera work
  // the control object is in the hand: show its four moves instead
  if (on && state.control) {
    // the small dot and the four moves
    document.querySelector('footer').innerHTML = `<div class="guide"><span class="stick"><i></i></span>${[['up', '↑', 'next'], ['down', '↓', 'previous'], ['right', '→', 'select'], ['left', '←', 'go back']].map(([k, arrow, does]) =>
      // one move, bright while it is made
      `<div class="guide-key${state.controlMove === k ? ' active' : ''}"><span class="tile" style="font-size:24px">${arrow}</span><p><b>${k[0].toUpperCase() + k.slice(1)}</b> = ${does}</p></div>`).join('')}</div>`;
    return;  // the normal gestures are not shown
  }
  // point / pinch / swipe / fist (greyed out without the camera)
  document.querySelector('footer').innerHTML = `<div class="guide${on ? '' : ' inactive'}">${[['point', 'Point', 'choose'], ['pinch', 'Pinch', 'open'], ['palm', 'Swipe', 'move'], ['fist', 'Fist', 'go back']].map(([k, name, does]) =>
    // one gesture, bright while it is made
    `<div class="guide-key${on && state.pose === k ? ' active' : ''}" data-pose="${k}"><span class="tile">${icon(k)}</span><p><b>${name}</b> = ${does}</p></div>`).join('')}</div>`;
}
