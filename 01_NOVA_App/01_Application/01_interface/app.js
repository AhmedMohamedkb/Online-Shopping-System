// NOVA web interface: draws the screens and reacts to hub messages
// (hand points, gestures, camera state, Bluetooth sign-in, ...) over a WebSocket.
const HUB_URL = 'ws://127.0.0.1:8765';  // the hub's WebSocket address
const ICON_NAMES = ['palm', 'point', 'pinch', 'fist', 'bag', 'menu', 'camera', 'camera-off', 'check', 'warning',  // icons loaded from assets/icon-<name>.svg
  'search', 'shield', 'bluetooth', 'chevron', 'arrow-left'];  // the rest of the names
const ICONS = {};  // icon name -> SVG text (filled by start())
const icon = (name, style = '') => `<span class="icon"${style ? ` style="${style}"` : ''}>${ICONS[name] || ''}</span>`;  // HTML for one icon

const state = {  // everything the page knows right now
  route: 'how', params: {}, history: [], started: false, heat: [], dwell: {}, gazeTime: 0,  // current screen, its parameters, the back history; started: style chosen and signed in; gaze data
  user: null, camera: 'off', hand: 'none', pose: 'none', cursor: null, landmarks: null,  // signed-in user; camera and hand status; hand shape; hand points
  bt: { devices: [], registered: null },  // nearby Bluetooth devices
  cart: {}, selected: null, justAdded: false,  // cart: product id -> quantity
  filters: { brands: new Set(), inStock: true, band: false }, staged: null, sort: 0, suggestion: 0,  // filters (Figma screens)
  mood: null, face: null, visit: null, verdict: null,  // expression on this page; the face in the header; the product that is open; what NOVA understood when it was closed
  detect: 'searching', signinAt: 0, palmSince: 0,  // when the sign-in screen opened; since when an open palm is shown
};
let focused = null;  // the highlighted button
let ws = null;  // the WebSocket to the hub
const SORTS = [['Popular', null], ['Price ↑', (a, b) => a.price - b.price], ['Price ↓', (a, b) => b.price - a.price]];  // sort orders (name, compare function)

// ---------- building blocks ----------
// A button. data-focus makes it highlightable; data-action says what a pinch (or click) does.
function btn(label, ic, { style = 'primary', size = 'lg', action = '', fist = false, block = false, id = '' } = {}) {
  // the text, the icon and what it does
  return `<button class="btn ${style} ${size}${block ? ' block' : ''}" data-focus data-action="${action}"${fist ? ' data-fist' : ''}${id ? ` data-id="${id}"` : ''} data-label="${label}">${icon(ic)}${label}</button>`;
}
const badge = (tone, text) => `<span class="badge ${tone}">${text}</span>`;  // a small colored label
const readout = (text, color = '') => `<p class="t-readout"${color ? ` style="color:${color}"` : ''}>${text}</p>`;  // a small upper-case caption
const viewfinder = '<div class="viewfinder"><i></i><i></i><i></i><i></i></div>';  // four camera corner marks
// A place where the live hand is drawn (a picture of a hand is shown until the camera sees one).
const handCanvas = (style, fallback = 'assets/pose-open-palm.svg') =>
  // a picture of a hand, and an empty drawing over it
  `<div class="hand-slot" style="position:absolute;${style}"><img src="${fallback}" style="width:100%;height:100%" class="hand-fallback"><canvas class="hand-canvas" style="inset:0;width:100%;height:100%"></canvas></div>`;

// Page title with a breadcrumb, an optional lead text and optional tools on the right.
function titleBlock(crumb, title, lead = '', right = '') {
  // the small path and the title
  return `<div class="title-block"><div><div class="breadcrumb">${icon('arrow-left')}${crumb}</div><h1 class="t-title">${title}</h1></div>
    ${lead ? `<p class="lead">${lead}</p>` : ''}<div class="spacer"></div>${right}</div>`;
}

// A product card (tall, or horizontal for result lists).
function productCard(p, { horizontal = false } = {}) {
  // brand, stock, name and summary
  const info = `<div class="meta"><span class="brand">${p.brand}</span>${badge('live', 'In stock')}</div>
    <p class="t-card">${p.name}</p><p class="t-caption">${p.summary}</p>`;
  // gesture hint at the bottom of the card
  const hint = `<span class="hint">${icon('point')}<span class="hint-text">Point: highlight · Pinch: open</span></span>`;
  return horizontal  // a wide card or a tall card
    // the wide card
    ? `<button class="card pcard h" data-focus data-action="product:${p.id}" data-label="${p.name}" data-hint="Highlighted · Pinch to open">
        <div class="stage">${view3d(p.id, '')}</div>
        <div class="info">${info}<p class="t-price">${egp(p.price)}</p>${hint}</div></button>`
    // the tall card
    : `<button class="card pcard" data-focus data-action="product:${p.id}" data-label="${p.name}" data-hint="Highlighted · Pinch to open">
        <div class="stage">${view3d(p.id, '')}</div><div class="stack gap-4" style="padding:0 4px">${info}</div>
        <p class="t-price" style="padding:0 4px">${egp(p.price)}</p>${hint}</button>`;
}

// A small product row: picture, brand, name, price.
function mini(p, extra = '') {
  // the picture on the left and the text next to it
  return `<div class="row" style="justify-content:flex-start;gap:16px">
    <div style="width:120px;height:120px;border-radius:14px;background:var(--sunken);display:grid;place-items:center;flex:none">${view3d(p.id, 'width:110px;height:92px')}</div>
    <div class="stack gap-4" style="flex:1"><div class="meta"><span class="brand">${p.brand}</span>${extra}</div>
    <p class="t-headline">${p.name}</p><p class="t-price">${egp(p.price)}</p><p class="t-caption">${p.summary}</p></div></div>`;
}

// Numbered steps: [number, title, subtitle, done].
function steps(items) {
  return items.map(([n, title, sub, done]) =>  // one box for each step
    // a check mark when it is done, else its number
    `<div class="step${done ? ' done' : ''}"><span class="num">${done ? icon('check') : n}</span><div><p class="t-strong">${title}</p><p class="t-caption">${sub}</p></div></div>`).join('');
}

// Checkout progress bar; current = the step number now (0 = Cart).
function progress(current) {
  const names =['Cart', 'Review', 'Confirm', 'Done'];  // the names of the steps
  // the title and the steps
  return `<div class="card pad stack gap-16">${readout('Checkout progress')}<div class="row">${steps(names.map((n, i) =>
    // done, now or next
    [`0${i + 1}`, n, i < current ? 'Done' : i === current ? 'Current step' : 'Next', i < current]))}</div></div>`;
}

// The filter panel (Figma screens). Changes are "staged" until "Apply filters" is pinched.
function filterPanel(products) {
  const f = state.staged || state.filters;  // show the staged choice if there is one
  const brands = [...new Set(products.map((p) => p.brand))];  // every brand once
  // a toggle chip
  const chip = (on, label, action) => `<button class="chip${on ? ' on' : ''}" data-focus data-action="${action}" data-label="${label}">${on ? icon('check') : ''}${label}</button>`;
  // the title of the panel
  return `<aside class="card stack gap-16" style="padding:20px;align-self:start">${readout('Gesture filters')}
    <div class="stack gap-8"><p class="t-caption">Brand · point then pinch</p><div style="display:flex;flex-wrap:wrap;gap:8px">${brands.map((b) => chip(f.brands.has(b), b, `brand:${b}`)).join('')}</div></div>
    <div class="stack gap-8"><p class="t-caption">Stock · focus + pinch</p><div>${chip(f.inStock, 'In stock only', 'instock')}</div></div>
    <div class="stack gap-8"><p class="t-caption">Price band · point + pinch</p><div>${chip(f.band, 'EGP 1,000–6,000', 'band')}</div></div>
    ${btn('Pinch to apply filters', 'pinch', { style: 'secondary', size: 'md', action: 'apply-filters', block: true })}</aside>`;
}

// The products that pass the filters, in the chosen sort order.
function applyFilters(list) {
  const f = state.filters;  // the filters that are in use
  let out = list.filter((p) => (!f.brands.size || f.brands.has(p.brand)) && (!f.band || (p.price >= 1000 && p.price <= 6000)));  // brand and price band
  const sort = SORTS[state.sort][1];  // the chosen order
  return sort ? [...out].sort(sort) : out;  // sort a copy
}

// Filter panel + product grid (category and search screens).
function resultGrid(list, total, label) {
  // count label and sort button
  const tools = `<div class="row" style="gap:12px">${badge('neutral', label)}${btn(`Sort: ${SORTS[state.sort][0]} · pinch to cycle`, 'pinch', { style: 'secondary', size: 'md', action: 'sort' })}</div>`;
  // the cards, or a "no products" note
  const grid = list.length
    // the cards in two columns
    ? `<div class="grid-2" style="align-content:start">${list.map((p) => productCard(p, { horizontal: true })).join('')}</div>`
    // the text when there is nothing
    : `<div class="card pad stack gap-8" style="align-self:start"><p class="t-card">No products match</p><p class="t-caption">Change the filters, then pinch “Apply filters”.</p></div>`;
  // the tools, and the filters next to the cards
  return { tools, body: `<div style="display:grid;grid-template-columns:280px 1fr;gap:24px">${filterPanel(total)}${grid}</div>` };
}

// ---------- screens (Figma frames; simple.js replaces the ones of the same name) ----------
// Each screen: hint (footer help text), render(params) returns its HTML, enter(params) runs when it opens,
// frame() runs on every camera picture. The numbers (01, 01B, ...) are the Figma frame numbers.
const SCREENS = {
  // 01 · Welcome / Gesture Setup
  welcome: {
    hint: 'Point at your phone · Pinch to sign in',  // the text at the bottom
    render() {  // draws the page
      const on = state.camera === 'on';  // does the camera work
      // Unnamed BLE devices change their address every few minutes, so only named devices can be an ID.
      const devices = state.bt.devices.filter((d) => d.name).slice(0, 6);
      // one chip per device, or a hint while searching
      const list = devices.length
        // one button for each phone
        ? `<div class="grid-2" style="gap:8px">${devices.map((d) => `<button class="chip" style="min-width:0" data-focus data-action="choose:${d.address.replace(/:/g, '-')}" data-label="${d.name}">
            ${icon('bluetooth')}<span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${d.name}</span>${d.userId ? badge('live', 'Registered') : ''}</button>`).join('')}</div>`
        // the text while it searches
        : '<p class="t-caption">Looking for nearby Bluetooth devices… Open your phone\'s Bluetooth settings so it is visible.</p>';
      // the title and the phones on the left, the hand on the right
      return `<div class="screen stack gap-24">
        <div style="display:grid;grid-template-columns:600px 1fr;gap:48px;height:500px">
          <div class="stack gap-16" style="justify-content:flex-end">
            ${readout('Smart electronics · Gaming · Computing')}
            <h1 class="t-display">Shop hands-free<br>with NOVA</h1>
            <p style="font-size:18px;line-height:28px" class="muted">Explore everyday electronics using simple hand gestures. Show a supported device to the camera to discover matching products.</p>
            <div class="card stack gap-12" style="padding:20px 24px;margin-top:4px">
              <div class="row"><div><p class="t-card">Sign in with your phone</p><p class="t-caption">Point at your phone in the list, then pinch. Next time, sign-in is automatic.</p></div>
                ${btn('Scan again · Pinch', 'bluetooth', { style: 'secondary', size: 'md', action: 'rescan' })}</div>
              ${list}
            </div>
          </div>
          <div class="night" style="height:500px">
            <div class="glow" style="left:-30px;top:60px"></div>${viewfinder}
            <div class="chip-night" style="position:absolute;left:48px;top:44px">${icon(on ? 'camera' : 'camera-off')}${on ? 'Camera on · Video never recorded' : 'Camera starting…'}</div>
            ${handCanvas('left:44px;top:72px;width:350px;height:400px')}
            <div class="stack gap-12" style="position:absolute;left:384px;top:119px;width:272px">
              ${readout('How NOVA sees you', 'var(--glow)')}<h2 class="t-title">Your hand is the controller</h2>
              <p style="color:var(--on-night-2)">The camera maps 21 points on your hand. Pointing only highlights — nothing is selected until your thumb and index meet in a pinch.</p>
            </div>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:880px 1fr;gap:16px">
          <div class="card pad stack gap-16">${readout('How the session starts')}<div class="row">${steps([
            // the last steps
            ['1', 'Point at your phone', 'In the list of nearby devices', false], ['2', 'Pinch to sign in', 'Bluetooth links your account', false], ['3', 'Shop with gestures', 'Next time, sign-in is automatic', false]])}</div></div>
          <div class="card pad row" style="justify-content:flex-start;gap:16px;align-items:flex-start">
            <span style="width:52px;height:52px;border-radius:14px;background:var(--action-subtle);color:var(--action);display:grid;place-items:center;flex:none">${icon('shield')}</span>
            <div class="stack gap-4">${readout('Privacy')}<p class="t-card">Video is never recorded</p><p class="t-caption">Only your hand points are used. The product camera shows live video on this computer only.</p></div></div>
        </div></div>`;
    },
  },

  // 01B · Bluetooth Sign-in
  signin: {
    hint: 'Bluetooth sign-in in progress',  // the text at the bottom
    render() {  // draws the page
      const u = state.user || {};  // the user being signed in
      const camOn = state.camera === 'on';  // does the camera work
      // the title and the text
      return `<div class="screen">${titleBlock('Session start · Bluetooth sign-in', 'Signing in over Bluetooth', 'Your trusted phone is recognized and signs you in automatically. No taps or gestures needed.')}
        <div class="split" style="grid-template-columns:640px 1fr">
          <div class="night" style="background:radial-gradient(circle at 50% 50%, #4c2ee0 0%, #2a1a8a 35%, #110e26 75%)">
            ${[150, 220, 290].map((r) => `<div style="position:absolute;left:50%;top:48%;width:${r * 2}px;height:${r * 2}px;margin:-${r}px 0 0 -${r}px;border:1.5px dashed rgba(161,144,255,.35);border-radius:50%"></div>`).join('')}
            <img src="assets/ill-phone.svg" style="position:absolute;left:176px;top:150px;width:288px;height:240px" alt="">
            <div class="chip-night" style="position:absolute;left:48px;top:46px">${icon('bluetooth')}Bluetooth · ${camOn ? 'Connected' : 'Connecting'}</div>
            <span class="tag" style="position:absolute;right:48px;top:44px;background:var(--warning-subtle);color:var(--warning)">${icon('bluetooth')}Trusted phone detected</span>
            <div class="caption-night row" style="position:absolute;left:110px;right:110px;bottom:40px;justify-content:center">${icon('bluetooth', 'color:var(--flare)')}<span>${camOn ? 'Camera on · Gesture controls are starting' : 'Gesture controls activate when the camera is ready.'}</span></div>
          </div>
          <div class="card pad stack gap-16" style="align-self:start">
            <div class="row" style="justify-content:flex-start;gap:14px"><span style="width:48px;height:48px;border-radius:14px;background:var(--warning-subtle);color:var(--warning);display:grid;place-items:center">${icon('bluetooth')}</span>
              <div><p class="t-card">Trusted phone recognized</p><p class="muted">Signing in ${u.name || ''} with ${u.device || 'your phone'}…</p></div></div>
            <div>${badge('live', 'Connecting automatically · No action needed')}</div>
            <p class="t-caption">If your phone isn't found, the store keeps waiting. Nothing to tap or click.</p>
            <div class="divider"></div>${readout('Bluetooth session start')}
            <div class="grid-2">${steps([['01', 'Phone linked beforehand', 'Set up before the session', true], ['02', 'Automatic recognition', `User ID ${u.userId || '—'}`, true],
              // the last two steps
              ['03', 'Camera starts', camOn ? 'Camera is on' : 'Right after sign-in', camOn], ['04', 'Hands-free control', 'Gestures control the store', false]])}</div>
            <div class="note neutral" style="align-items:center">${badge('live', 'Camera starts after sign-in')}<p class="t-caption" style="color:var(--content)">Bluetooth signs you in first; the camera starts automatically after.</p></div>
          </div></div></div>`;
    },
  },

  // 01C · Session Ready
  ready: {
    hint: 'Show an open palm to start',  // the text at the bottom
    render() {  // draws the page
      const u = state.user || {};  // the signed-in user
      const live = state.hand === 'tracked';  // a hand is in view
      // the title and the text
      return `<div class="screen">${titleBlock('Session ready', 'Session ready', `Signed in as ${u.name || 'you'} with your trusted phone. The camera is on and ready to detect your hand.`)}
        <div class="split" style="grid-template-columns:640px 1fr">
          <div class="night">
            <div class="glow" style="left:110px;top:90px"></div>
            ${live ? handCanvas('left:120px;top:90px;width:400px;height:400px') : '<img src="assets/ill-phone.svg" style="position:absolute;left:176px;top:150px;width:288px;height:240px" alt="">'}
            <div class="chip-night" style="position:absolute;left:48px;top:46px">${icon('bluetooth')}Bluetooth sign-in · Completed</div>
            <span class="tag live" style="position:absolute;right:48px;top:44px">${icon('check')}Signed in</span>
            <div class="caption-night row" style="position:absolute;left:130px;right:130px;bottom:40px;justify-content:center">${icon(live ? 'palm' : 'check', 'color:var(--flare)')}<span>${live ? 'Hand detected · Hold an open palm' : 'Camera ready · Waiting for your hand'}</span></div>
          </div>
          <div class="card pad stack gap-16" style="align-self:start">
            <div class="row" style="justify-content:flex-start;gap:14px"><span style="width:48px;height:48px;border-radius:14px;background:var(--live-subtle);color:var(--live);display:grid;place-items:center">${icon('check')}</span>
              <div><p class="t-card">${live ? 'Hand detected · Hold an open palm' : 'Camera ready · Waiting for your hand'}</p><p class="muted">Bluetooth sign-in started the session. Camera and hand gestures are now on.</p></div></div>
            ${btn('Open palm gesture · Start browsing', 'palm', { action: 'go:home', block: true, id: 'start' })}
            <p class="t-caption">Show an open palm to the camera and hold it for a moment to begin.</p>
            <div class="divider"></div>${readout('Session start')}
            <div class="grid-2">${steps([['', 'Phone connected', 'Trusted phone recognized', true], ['', 'Signed in', `Account ${u.userId || ''} matched`, true],
              // the last two steps
              ['', 'Camera active', 'Ready to detect your hand', state.camera === 'on'], ['', 'Privacy', 'Camera video is never recorded', true]])}</div>
          </div></div></div>`;
    },
    frame() {  // runs for every camera picture
      // Holding an open palm for 0.6 s starts browsing (the "Open palm gesture · Start browsing" step).
      if (state.pose === 'palm') {  // the hand is open
        state.palmSince = state.palmSince || performance.now();  // remember when the palm appeared
        if (performance.now() - state.palmSince > 600) { state.palmSince = 0; go('home'); }  // held long enough
      } else state.palmSince = 0;  // not a palm: reset
    },
  },

  // 02 · Home / Gesture Browse
  home: {
    hint: 'Move palm to browse',  // the text at the bottom
    render() {  // draws the page
      // the big picture, the sections and the popular products
      return `<div class="screen" style="display:grid;grid-template-columns:664px 1fr;grid-template-rows:324px auto auto;gap:20px 24px">
        <div class="night" style="padding:32px 36px">
          <div class="glow" style="left:392px;top:-30px"></div>
          ${view3d('headphones', 'position:absolute;left:340px;top:0;width:324px;height:324px')}
          <div class="stack gap-12" style="position:relative;width:360px">
            ${readout('NOVA online store / Egypt', 'var(--glow)')}
            <h1 class="t-title">Your next upgrade starts here.</h1>
            <p style="color:var(--on-night-2);width:340px">Shop trusted tech brands with clear specs, local EGP pricing and stock status.</p>
            <div style="height:8px"></div>
            <div>${btn('Browse headphones · Pinch', 'pinch', { style: 'on-night', action: 'cat:headphones' })}</div>
          </div></div>
        <div class="stack gap-12">
          <div class="stack gap-4">${readout('Shop by category')}<div class="row" style="align-items:flex-end"><h2 class="t-headline">Gear for work, study &amp; play</h2><p class="t-caption">Headsets, keyboards, displays and everyday essentials.</p></div></div>
          <div class="grid-2" style="gap:12px">${CATEGORIES.map((c) => `<button class="card cat-tile" data-focus data-action="cat:${c.id}" data-label="${c.name}">
            <span class="stage">${view3d(c.id, '')}</span><span class="txt"><span class="t-card" style="display:block">${c.name}</span><span class="t-caption">${c.sub}</span></span>${icon('chevron')}</button>`).join('')}</div>
        </div>
        <div class="row" style="grid-column:1/3"><h2 class="t-headline">Popular right now</h2>
          ${btn('Search: Headphones · Pinch', 'search', { style: 'secondary', size: 'md', action: 'search:0' })}
          <span class="hint">${icon('point')}Product catalogue · browse by hand</span></div>
        <div class="grid-4" style="grid-column:1/3">${POPULAR.map((id) => productCard(product(id))).join('')}</div></div>`;
    },
  },

  // 03 · Category / Product Focus
  category: {
    hint: 'Point to highlight · Pinch to open',  // the text at the bottom
    render({ cat }) {  // draws the page
      const c = CATEGORIES.find((x) => x.id === cat) || CATEGORIES[0];  // the category (the first one if unknown)
      const all = PRODUCTS.filter((p) => p.cat === c.id);  // its products
      const list = applyFilters(all);  // after the filters
      // the tools and the cards
      const { tools, body } = resultGrid(list, all, `${list.length} product${list.length === 1 ? '' : 's'}`);
      // the title and the cards
      return `<div class="screen">${titleBlock(`Home / ${c.name}`, c.name, c.lead, tools)}${body}</div>`;
    },
  },

  // 04 · Search Results / Gesture Search
  search: {
    hint: 'Pinch: next suggestion',  // the text at the bottom
    render() {  // draws the page
      const q = SEARCH_SUGGESTIONS[state.suggestion];  // the suggested search word (no typing needed)
      const all = PRODUCTS.filter((p) => `${p.name} ${p.cat} ${p.type} ${p.summary}`.toLowerCase().includes(q.replace(/s$/, '')));  // products that contain it (without a plural s)
      const list = applyFilters(all);  // after the filters
      // the tools and the cards
      const { tools, body } = resultGrid(list, all, `${list.length} result${list.length === 1 ? '' : 's'} for “${q}”`);
      // the title and the cards
      return `<div class="screen">${titleBlock('Home / Search results', `${q[0].toUpperCase() + q.slice(1)} results`, '', tools)}
        <button class="card row" data-focus data-action="suggest" data-label="Next suggestion" style="width:640px;height:56px;padding:0 12px 0 22px;margin:-8px 0 20px;border-radius:999px">
          <span class="row" style="gap:12px">${icon('search')}<span>Suggested search: ${q} · no typing</span></span>
          <span class="chip-night" style="background:var(--night)">${icon('pinch', 'color:var(--flare)')}Pinch: next suggestion</span></button>
        ${body}</div>`;
    },
  },

  // 07 · Selection Confirmation
  confirm: {
    hint: 'Pinch confirms · Fist returns',  // the text at the bottom
    render({ id }) {  // draws the page
      const p = product(id);  // the product
      // the title and the text
      return `<div class="screen">${titleBlock('Home / Camera recognition / Confirm selection', 'Confirm your selection', 'Review the suggested catalogue match. Pinch confirms your selection.')}
        <div class="split" style="grid-template-columns:760px 1fr">
          <div class="night">${viewfinder}
            <div class="chip-night" style="position:absolute;left:48px;top:46px">Camera active · Video not recorded</div>
            <div style="position:absolute;left:90px;top:150px;width:352px;height:304px;border:2px solid var(--glow);border-radius:22px">${view3d(p.id, 'position:absolute;left:20px;top:20px;width:312px;height:260px')}</div>
            <span class="tag accent" style="position:absolute;left:90px;top:110px">${icon('pinch')}Suggested match · Pinch to confirm</span>
            ${handCanvas('left:470px;top:150px;width:252px;height:288px')}
            <div class="caption-night" style="position:absolute;left:184px;bottom:46px">Suggested match · Camera video is not recorded.</div>
          </div>
          <div class="card pad stack gap-16">
            ${mini(p, badge('action', 'Suggested'))}
            <div><p class="t-card">Is this the right product?</p><p class="muted">Check the model and price. Confirm only if the catalogue match is correct.</p></div>
            ${readout('Gesture controls', 'var(--secondary)')}
            <div class="gesture-line"><span class="tile">${icon('pinch')}</span>Pinch fingers · Confirm this selection</div>
            <div class="gesture-line"><span class="tile">${icon('fist')}</span>Closed fist · Return to camera</div>
            <div class="spacer"></div>
            ${btn('Confirm selection · Pinch', 'pinch', { action: `selected:${p.id}`, block: true })}
            ${btn('Return to camera · Closed fist', 'fist', { style: 'secondary', action: 'back', fist: true, block: true })}
            <p class="t-caption">Pinch confirms the suggested match. Continue to the cart only after confirming selection.</p>
          </div></div></div>`;
    },
  },

  // 07B · Selection Confirmed
  selected: {
    hint: 'Pinch recognized · Selected',  // the text at the bottom
    render({ id }) {  // draws the page
      const p = product(id);  // the product
      // the title and the text
      return `<div class="screen">${titleBlock('Home / Selection confirmed', 'Selection confirmed', `Pinch recognized. ${p.name} is now your selected product.`)}
        <div class="split" style="grid-template-columns:760px 1fr">
          <div class="night">${viewfinder}
            <div class="chip-night" style="position:absolute;left:48px;top:46px">${icon('pinch', 'color:var(--flare)')}Pinch recognized</div>
            <span class="tag live" style="position:absolute;left:70px;top:170px">${icon('check')}Selected</span>
            ${view3d(p.id, 'position:absolute;left:70px;top:210px;width:240px;height:200px')}
            ${handCanvas('left:360px;top:70px;width:336px;height:384px', 'assets/pose-pinch-nova.svg')}
            <div class="caption-night" style="position:absolute;left:144px;right:144px;bottom:46px;text-align:center">Confirmed by your pinch — detection alone never selects.</div>
          </div>
          <div class="card pad stack gap-16">
            <div class="note live" style="padding:12px 14px;align-items:center">${icon('check')}<span class="t-label">Confirmed · ${p.name} selected</span></div>
            ${mini(p, badge('live', 'Selected'))}
            <div><p class="t-card">You selected this product</p><p class="muted">The selection was confirmed only after your pinch gesture was recognized.</p></div>
            ${readout('What next?', 'var(--secondary)')}
            <div class="gesture-line"><span class="tile">${icon('pinch')}</span>Point to focus · Pinch to go to cart</div>
            <div class="gesture-line"><span class="tile">${icon('fist')}</span>Closed fist · Undo selection</div>
            <div class="spacer"></div>
            <div style="display:grid;grid-template-columns:1fr 223px;gap:12px">${btn('Go to cart · Pinch', 'bag', { action: `add:${p.id}` })}${btn('Undo · Closed fist', 'fist', { style: 'secondary', action: 'undo', fist: true })}</div>
            <p class="t-caption">Next: your cart. The product is added only after your pinch confirmation.</p>
          </div></div></div>`;
    },
  },

  // 08 · Shopping Cart
  cart: {
    hint: 'Pinch to adjust',  // the text at the bottom
    render() {  // draws the page
      const lines = Object.entries(state.cart);  // [product id, quantity] pairs
      const count = lines.reduce((s, [, q]) => s + q, 0);  // number of items
      const total = lines.reduce((s, [id, q]) => s + product(id).price * q, 0);  // total price
      const last = lines.length ? product(lines[lines.length - 1][0]) : null;  // the product added last
      // left side: the "added" note, one card per product, or an empty-cart card
      const left = lines.length ? `
        ${state.justAdded && last ? `<div class="note live" style="align-items:center">${icon('check')}<span class="t-label">${last.name} added · Cart (${count}) · ${egp(total)}. Pinch −/+ to adjust or focus Remove and pinch.</span></div>` : ''}
        ${lines.map(([id, q]) => { const p = product(id); return `<div class="card row" style="padding:22px;gap:24px">
          <div style="width:150px;height:150px;border-radius:14px;background:var(--sunken);display:grid;place-items:center;flex:none">${view3d(p.id, 'width:138px;height:115px')}</div>
          <div class="stack gap-4" style="flex:1">${readout(CATEGORIES.find((c) => c.id === p.cat).name, 'var(--secondary)')}<p class="t-headline">${p.name}</p><p class="t-caption">${p.type} · ${p.summary}</p><div style="margin-top:8px">${badge('live', 'In stock · Free shipping')}</div></div>
          <div class="stack gap-12" style="align-items:flex-end"><p class="t-headline" style="font-weight:700">${egp(p.price * q)}</p>
            <div class="row" style="gap:4px;padding:4px;border-radius:999px;border:1.5px solid var(--border)">
              <button class="btn secondary md" style="width:44px;padding:0;border:0;font-size:22px" data-focus data-action="qty:${id}:-1" data-label="Decrease ${p.name}">−</button>
              <span class="t-card" style="width:44px;text-align:center">${q}</span>
              <button class="btn secondary md" style="width:44px;padding:0;border:0;font-size:22px" data-focus data-action="qty:${id}:1" data-label="Increase ${p.name}">+</button></div>
            ${btn('Remove · Pinch', 'pinch', { style: 'secondary', size: 'md', action: `remove:${id}` })}</div></div>`; }).join('')}
        <span class="chip-night" style="background:var(--night);align-self:flex-start">${icon('palm', 'color:var(--flare)')}Palm focus: −/+ or Remove · pinch to act</span>`
        // the card for an empty cart
        : `<div class="card pad stack gap-12"><p class="t-card">Your cart is empty</p><p class="muted">Select a product and confirm it with a pinch to add it here.</p><div>${btn('Browse headphones · Pinch', 'pinch', { action: 'cat:headphones' })}</div></div>`;
      // the title and the text
      return `<div class="screen">${titleBlock('Home / Cart', 'Shopping cart', `${count} product${count === 1 ? '' : 's'} · Open palm moves focus; pinch selects a product or control.`)}
        <div style="display:grid;grid-template-columns:860px 1fr;gap:24px">
          <div class="stack gap-16">${left}${progress(0)}</div>
          <div class="card pad stack gap-16" style="align-self:start">${readout('Order summary')}
            <div class="row"><span>Subtotal (${count} item${count === 1 ? '' : 's'})</span><b>${egp(total)}</b></div>
            <div class="row"><span>Delivery</span><b style="color:var(--live)">Free</b></div><div class="divider"></div>
            <div class="row"><span>Total</span><span class="t-headline" style="font-weight:700">${egp(total)}</span></div>
            <p class="t-caption">Focus an action with an open palm, pinch to activate.</p>
            ${lines.length ? btn('Review order · Pinch', 'pinch', { action: 'go:review', block: true }) : ''}
            ${btn('Back to products · Closed fist', 'fist', { style: 'secondary', action: 'back', fist: true, block: true })}</div></div></div>`;
    },
    enter() { setTimeout(() => { state.justAdded = false; }, 0); },  // show the "added" note only once
  },

  // 09 · Order Review
  review: {
    hint: 'Pinch to continue',  // the text at the bottom
    render() {  // draws the page
      const lines = Object.entries(state.cart);  // [product id, quantity] pairs
      const total = lines.reduce((s, [id, q]) => s + product(id).price * q, 0);  // total price
      // the title and the text
      return `<div class="screen">${titleBlock('Home / Cart / Order review', 'Review your order', 'Check products and total. This is a simulated checkout; no payment is collected.')}
        <div style="display:grid;grid-template-columns:860px 1fr;gap:24px">
          <div class="stack gap-16"><div class="card pad stack gap-16">${readout('Your order')}
            ${lines.map(([id, q]) => { const p = product(id); return `<div class="row"><div class="row" style="gap:20px"><div style="width:120px;height:120px;border-radius:14px;background:var(--sunken);display:grid;place-items:center">${view3d(p.id, 'width:108px;height:90px')}</div>
              <div><p class="t-card">${p.name} · Qty ${q}</p><p class="t-caption">${p.type} · ${p.summary}</p></div></div><span class="t-headline" style="font-weight:700">${egp(p.price * q)}</span></div>`; }).join('')}
            <div class="divider"></div><div class="row"><span>Delivery</span><b style="color:var(--live)">Free</b></div><div class="divider"></div>
            <div class="row"><span>Order total</span><span class="t-title">${egp(total)}</span></div>
            <div>${badge('neutral', 'Simulated checkout · No payment collected')}</div></div>${progress(1)}</div>
          <div class="card pad stack gap-16" style="align-self:start">${readout('Next step')}
            <div class="note live">${icon('check')}<div><p class="t-label">Ready for confirmation</p><p class="t-caption" style="color:var(--live)">Pinch continues to order confirmation. Cart remains unchanged until you confirm.</p></div></div>
            ${btn('Continue to confirm · Pinch', 'pinch', { action: 'go:confirmOrder', block: true })}
            ${btn('Back to cart · Closed fist', 'fist', { style: 'secondary', action: 'back', fist: true, block: true })}</div></div></div>`;
    },
  },

  // 11 · Confirm Order
  confirmOrder: {
    hint: 'Pinch confirms · Fist cancels',  // the text at the bottom
    render() {  // draws the page
      const lines = Object.entries(state.cart);  // [product id, quantity] pairs
      const count = lines.reduce((s, [, q]) => s + q, 0);  // number of items
      const total = lines.reduce((s, [id, q]) => s + product(id).price * q, 0);  // total price
      // the hand on the left and the order on the right
      return `<div class="screen"><div class="breadcrumb">${icon('arrow-left')}Home / Cart / Order review / Confirm</div>
        <div class="card" style="display:grid;grid-template-columns:380px 1fr;width:1000px;height:600px;margin:20px auto 0;overflow:hidden;border-radius:32px;box-shadow:0 24px 48px rgba(23,20,43,.12)">
          <div class="night" style="border-radius:0;background:radial-gradient(circle at 50% 50%, #4c2ee0 0%, #2a1a8a 40%, #110e26 85%)">
            ${handCanvas('left:44px;top:96px;width:294px;height:336px')}
            <div class="chip-night" style="position:absolute;left:32px;top:32px">${icon('pinch', 'color:var(--flare)')}Pinch-ready</div>
            <div class="caption-night stack" style="position:absolute;left:32px;bottom:32px"><span>Pinch · Confirm order</span><span style="color:var(--on-night-2)">Closed fist · Cancel</span></div></div>
          <div class="stack gap-16" style="padding:72px 48px 48px">${readout('Confirm order')}<h1 class="t-title">Place this simulated order?</h1>
            <p class="muted" style="font-size:18px;line-height:28px">Confirming ${count} product${count === 1 ? '' : 's'} totalling ${egp(total)}.<br>No payment or delivery will take place.</p>
            ${lines.map(([id, q]) => { const p = product(id); return `<div class="row" style="background:var(--sunken);border-radius:14px;padding:12px 16px 12px 12px"><div class="row" style="gap:14px"><span style="width:64px;height:64px;border-radius:10px;background:var(--raised);display:grid;place-items:center">${view3d(p.id, 'width:58px;height:48px')}</span><span class="t-strong">${p.name} · Qty ${q}</span></div><span class="t-price">${egp(p.price * q)}</span></div>`; }).join('')}
            <div class="note live" style="padding:12px 14px;align-items:center">${icon('check')}<span class="t-label">Gesture recognized · Pinch confirms; closed fist cancels.</span></div>
            <div class="grid-2" style="gap:12px">${btn('Confirm order · Pinch', 'pinch', { action: 'place-order' })}${btn('Cancel · Closed fist', 'fist', { style: 'secondary', action: 'back', fist: true })}</div>
          </div></div></div>`;
    },
  },

  // 12 · Order Success
  success: {
    hint: 'Pinch to return home',  // the text at the bottom
    render() {  // draws the page
      const o = state.lastOrder || { count: 0, total: 0 };  // the order just placed
      // the picture on the left and the order on the right
      return `<div class="screen"><div class="breadcrumb" style="margin-bottom:24px">${icon('arrow-left')}Home / Simulated order complete</div>
        <div style="display:grid;grid-template-columns:560px 1fr;gap:24px">
          <div class="night" style="height:660px"><div class="glow" style="left:70px;top:90px"></div>
            <div style="position:absolute;left:220px;top:240px;width:120px;height:120px;border-radius:50%;background:var(--live);color:#fff;display:grid;place-items:center;box-shadow:0 0 0 18px rgba(10,118,80,.25)">${icon('check', 'width:64px;height:64px')}</div>
            <div class="caption-night row" style="position:absolute;left:77px;right:77px;bottom:40px;gap:10px">${icon('palm', 'color:var(--flare)')}Open palm to focus Return home, then pinch.</div></div>
          <div class="card stack gap-16" style="padding:41px;align-self:start">${readout('Simulated order')}<h1 class="t-title">Order simulated successfully</h1>
            <div>${badge('live', 'Order placed · Simulated')}</div>
            <p class="t-headline">${o.count} product${o.count === 1 ? '' : 's'} · Total ${egp(o.total)}</p>
            <p class="muted">Prototype only — no real payment was collected and no delivery occurred.</p>
            ${btn('Return home · Pinch', 'pinch', { action: 'home-reset', block: true })}
            <div class="stack gap-12" style="margin-top:8px">${readout('Checkout progress')}<div class="row">${steps(['Cart', 'Review', 'Confirm', 'Done'].map((n) => ['', n, 'Done', true]))}</div></div>
          </div></div></div>`;
    },
  },

  // 13 · Feedback and Recovery (reference sheet of every feedback state)
  states: {
    hint: 'Feedback states',  // the text at the bottom
    render() {  // draws the page
      // [tone, icon, title, text, explanation] of every feedback message
      const cards = [['live', 'check', 'Cart updated', 'Product added · Cart (1)', 'Pinch added the item; feedback clears automatically.'],
        // a gesture that was not understood
        ['warning', 'warning', 'Gesture not recognized', 'I didn’t recognize that gesture. Try again.', 'Swipe with an open palm, point to highlight, pinch to select; a closed fist cancels.'],
        // the camera found something
        ['action', 'camera', 'Object detected · Tracking', 'Possible match shown', 'The object match is only a suggestion; pinch confirms selection.'],
        // the camera found nothing
        ['warning', 'warning', 'Object not detected', 'No supported product is in view.', 'Reposition the product in view and retry. Closed fist returns; cart is unchanged.'],
        // the number in the cart changed
        ['live', 'check', 'Quantity updated', 'Quantity and total updated', 'Pinch − / + updates quantity and total immediately.'],
        // NOVA waits for the phone
        ['neutral', 'bluetooth', 'Waiting for your phone', 'Camera and gestures start when your trusted phone is detected.', 'Nothing to tap or click.'],
        // the product was confirmed
        ['live', 'pinch', 'Product selection confirmed', 'Pinch recognized · product selected.', 'The match is confirmed only after the user reviews and pinches.'],
        // no hand can be seen
        ['warning', 'palm', 'No hand detected', 'Show an open palm to the camera.', 'Tracking pauses until a hand is back in view. Cart contents are preserved.']];
      // the title and one card for each message
      return `<div class="screen">${titleBlock('Interaction states / Feedback and recovery', 'Interaction feedback states', 'Each state appears live in the store as a message or in the header status.')}
        <div class="grid-4">${cards.map(([tone, ic, h, t, s]) => `<div class="toast ${tone}" style="width:auto;animation:none;box-shadow:none"><div class="head"><span class="tile">${icon(ic)}</span>${readout(h, 'var(--secondary)')}</div><p class="t-strong">${t}</p><p class="t-caption">${s}</p></div>`).join('')}</div>
        <div style="margin-top:24px">${btn('Back · Closed fist', 'fist', { style: 'secondary', action: 'back', fist: true })}</div></div>`;
    },
  },
  ...SIMPLE_SCREENS,  // the simple screens (simple.js) replace the ones with the same name
};

// ---------- actions ----------
// What a button does. Its data-action "name:arg1:arg2" calls ACTIONS[name](arg1, arg2).
const ACTIONS = {
  go: (r) => go(r),  // open a screen
  back: () => back(),  // previous screen
  cat: (cat) => go('category', { cat }),  // open a category
  rotate: (id) => setRotating(id),  // start turning a 3D model by hand
  theme: (t) => {  // a style was chosen
    state.history = [];  // there is no way back from here
    if (!hasAccount()) { saveTheme(t); return go(state.started ? 'home' : 'ready'); }  // a guest chooses on every visit
    if (state.gender) return;  // an account keeps the one it was made with
    // the store saves the gender of the account
    shop('POST', 'account', { user: state.user.userId, gender: t }).then(({ gender }) => {
      state.gender = gender; saveTheme(gender); go(state.started ? 'home' : 'ready');  // use its look and go on
    }, (err) => toast('warning', 'warning', 'Not saved', plain(err.message)));  // it could not be saved
  },
  product: (id) => go('product', { id }),  // open a product
  camera: (id) => go('camera', { id }),  // open "Show me a product"
  tryon: (id) => go('tryon', { id }),  // open "Try it on"
  confirm: (id) => go('confirm', { id }),  // Figma: confirm a camera match
  select: (id) => { state.selected = id; go('selected', { id }); },  // Figma: selection confirmed
  selected: (id) => { state.selected = id; go('selected', { id }); },  // the product is chosen
  undo: () => { state.selected = null; toast('neutral', 'arrow-left', 'Selection undone', 'Nothing was added to your cart.'); back(); },  // Figma: undo the selection
  add: (id) => {  // add one to the cart
    // all pieces are in the cart already
    if ((state.cart[id] || 0) >= product(id).stock) return toast('warning', 'warning', 'Sold out', `There is no more ${product(id).name} in stock.`);
    state.cart[id] = (state.cart[id] || 0) + 1; state.justAdded = true;  // add one and remember that it is new
    toast('live', 'check', 'Cart updated', `${product(id).name} added · Cart (${cartCount()})`);  // say that it was added
    go('cart');  // open the cart
  },
  qty: (id, d) => {  // one more (+1) or one less (-1)
    const q = (state.cart[id] || 0) + Number(d);  // the new number
    if (q <= 0) return ACTIONS.remove(id);  // none left: remove it
    // there are not so many
    if (q > product(id).stock) return toast('warning', 'warning', 'No more in stock', `We have ${product(id).stock} of ${product(id).name}.`);
    state.cart[id] = q; render();  // save the number and draw the cart again
    // say what changed
    toast('live', 'check', 'Quantity updated', `${product(id).name} · Qty ${q} · Total ${egp(cartTotal())}`);
  },
  // Update: change your mind about a product; Home moves it up or down the next time it opens.
  rate: (id, what) => { tellActivity(what, [id]); toast('live', 'check', 'History updated', what === 'liked' ? `${product(id).name}: you like it. It moves up on Home.` : `${product(id).name}: not for you. It moves down on Home.`); },
  'undo-mood': () => undoMood(),  // Home: what NOVA read from the face was wrong
  forget: (id) => { exp.forgot = true; ACTIONS.forgetOne(id); },  // "Remove" on My history (also marks test task T8 done)
  forgetOne: (id) => { tellActivity('forget', [id]); toast('neutral', 'check', 'Removed from your history', `NOVA no longer uses the ${product(id).name}.`); },  // delete one product from the history
  'forget-all': () => { exp.forgot = true; ACTIONS.forgetAll(); },  // "Yes, clear it"
  forgetAll: () => { tellActivity('forget_all', []); state.history = []; go('myHistory'); toast('neutral', 'check', 'History cleared', 'NOVA starts fresh for you.'); },  // delete the whole history
  remove: (id) => { delete state.cart[id]; render(); toast('neutral', 'check', 'Item removed', 'Cart count and total recalculated.'); },  // remove a product from the cart
  'place-order': async () => {  // demo order: saved by the store, which takes it out of the stock
    const items = { ...state.cart };  // what is in the cart
    try {
      state.lastOrder = cmp.pid ? { count: cartCount(), total: cartTotal() } : await shop('POST', 'orders', { user: buyer(), items });  // the comparison test must not use up the stock
    // the store refused: say why
    } catch (err) { go('cart'); return toast('warning', 'warning', 'Not ordered', plain(err.message)); }
    // remember what was bought, empty the cart and say thank you
    tellActivity('bought', Object.keys(items)); state.cart = {}; state.history = []; go('success');
  },
  kind: (s) => { state.section = s; state.page = 0; state.history = []; go('home'); },  // from the camera: Home with that section
  section: (s) => { state.section = s === 'all' ? null : s; state.page = 0; render(); },  // Home: show one section
  page: (d) => { state.page = (state.page || 0) + Number(d); render(); },  // Home: next / previous page
  choose: (addr) => {  // the user pinched their phone in the Bluetooth list
    const d = state.bt.devices.find((x) => x.address === addr.replace(/-/g, ':'));  // the address was written with - instead of :
    if (!d) return;  // the phone is not in the list any more
    if (!d.userId && state.route !== 'newAccount') return go('newAccount', { address: addr });  // a phone NOVA has not met: ask for a name first
    send({ type: 'command', cmd: 'bt_choose', address: d.address, name: d.name, rssi: d.rssi, kind: d.kind, as: d.userId ? undefined : plain(state.newName).trim() });  // ask the Bluetooth service to sign in with it
    toast('action', 'bluetooth', 'Signing in', `Linking ${d.name} over Bluetooth…`);  // say what happens
  },
  fresh: () => go('welcome', { fresh: true }),  // make a new account: no phone signs in by itself
  // switch the eye tracking on or off
  notices: (v) => { notices(v === 'on'); render(); toast('neutral', 'check', 'Saved', v === 'on' ? 'NOVA notices what you look at again.' : 'NOVA stopped, and forgot where you looked.'); },
  'cmp-rate': (key, n) => cmpRateAnswer(key, n),  // comparison test: one answer
  'cmp-rated': () => cmpRated(),  // comparison test: all three answered
  begin: () => begin(),  // signed in: the eye dots, then Home
  guest: () => {  // no phone with Bluetooth: a visit that keeps no history
    // a visitor without an account
    const guest = { type: 'user', state: 'signed_in', userId: 'GUEST', name: 'Guest', device: 'guest' };
    send(guest); handle(guest);  // tell the services and the page itself
  },
  'skip-dots': () => { if (performance.now() - state.dotsAt > 2500) go('home'); },  // not by the hand that is still going down
  'face-enroll': () => { send({ type: 'command', cmd: 'face_enroll' }); toast('action', 'camera', 'Saving your face', 'Look at the camera for a moment…'); },  // save the user's face
  rescan: () => { send({ type: 'command', cmd: 'bt_scan' }); toast('neutral', 'bluetooth', 'Scanning', 'Looking for nearby Bluetooth devices…'); },  // scan Bluetooth again now
  'home-reset': () => { state.history = []; go('home'); },  // Home with an empty back history
  search: (i) => { state.suggestion = Number(i) || 0; go('search'); },  // Figma: open search
  suggest: () => { state.suggestion = (state.suggestion + 1) % SEARCH_SUGGESTIONS.length; render(); },  // next suggested search
  sort: () => { state.sort = (state.sort + 1) % SORTS.length; render(); },  // next sort order
  brand: (b) => { stage(); state.staged.brands.has(b) ? state.staged.brands.delete(b) : state.staged.brands.add(b); render(); },  // toggle a brand filter
  instock: () => { stage(); state.staged.inStock = !state.staged.inStock; render(); },  // toggle "in stock only"
  band: () => { stage(); state.staged.band = !state.staged.band; render(); },  // toggle the price band
  'apply-filters': () => { if (state.staged) state.filters = state.staged; state.staged = null; render(); toast('live', 'check', 'Filters applied', 'The product list is updated.'); },  // use the staged filters
  guide: () => openGuide(),  // open the gesture guide
  'close-guide': () => closeGuide(),  // close it
};
const stage = () => { state.staged ||= { ...state.filters, brands: new Set(state.filters.brands) }; };  // start a copy of the filters to change
const cartCount = () => Object.values(state.cart).reduce((a, b) => a + b, 0);  // items in the cart
const cartTotal = () => Object.entries(state.cart).reduce((s, [id, q]) => s + product(id).price * q, 0);  // cart total price

// Runs a button's action (after a short "pressed" animation).
function run(el) {
  if (!el) return;  // nothing is highlighted
  el.classList.remove('pressed'); void el.offsetWidth; el.classList.add('pressed');  // restart the press animation
  const [name, ...args] = (el.dataset.action || '').split(':');  // "add:phone" -> "add", ["phone"]
  setTimeout(() => ACTIONS[name] && ACTIONS[name](...args), 120);  // let the press feedback show first
}

// ---------- navigation ----------
// Opens a screen and remembers the current one for "back".
function go(route, params = {}) {
  if (route === 'home') state.started = true;  // reaching Home means the store has started
  state.rotating = null;  // stop turning any 3D model
  if (state.route !== route || JSON.stringify(params) !== JSON.stringify(state.params)) state.history.push([state.route, state.params]);  // remember where we were (not the same page twice)
  const from = state.route;  // the page before
  state.route = route; state.params = params; state.staged = null; focused = null;  // this is the page now
  leavePage(from);  // what the face said about the product that was open
  SCREENS[route].enter && SCREENS[route].enter(params);  // the screen's own start code
  render();  // draw it
}
// Goes back one screen (never back into the sign-in screens).
function back() {
  state.rotating = null;  // stop turning the 3D model
  if (!state.user) { state.history = []; return state.route === 'how' ? undefined : go('how'); }  // nobody is signed in yet
  const signedIn = ['how', 'welcome', 'face', 'signin', 'ready'];  // screens we never go back to
  const prev = state.history.pop(), from = state.route;  // the page before this one, and this one
  if (!prev || signedIn.includes(prev[0])) { if (state.route !== 'home') { state.route = 'home'; state.params = {}; leavePage(from); render(); } return; }  // nothing to go back to: Home
  [state.route, state.params] = prev; focused = null; state.staged = null;  // this is the page now
  leavePage(from);  // what the face said about the product that was open
  SCREENS[state.route].enter && SCREENS[state.route].enter(state.params);  // its own start code
  render();  // draw it
}

// ---------- rendering ----------
// Draws the current screen and tells the services what it needs.
function render() {
  const main = document.querySelector('main');  // the place for the page
  const keep = focused && focused.dataset.action;  // the highlighted button's action, to find it again
  main.innerHTML = SCREENS[state.route].render(state.params);  // the screen's HTML
  if (state.route !== render.last) main.firstElementChild.classList.add('enter');  // animate only real page changes
  render.last = state.route;  // remember this page
  startOrStopScan();  // the product camera on its page only
  syncFace();  // which face features are needed
  syncPhone();  // automatic phone sign-in on the phone screen only
  syncHeat();  // heatmap drawing
  syncTryon();  // try-on stream
  updateViewer();  // 3D viewer hint
  cmpRoute();  // comparison test: count wrong pages
  renderHeader();  // the bar at the top
  // Keep the same item focused across re-renders; otherwise start on the screen's primary action.
  focused = (keep && focusables().find((e) => e.dataset.action === keep))
    // or the first button, card or item
    || main.querySelector('.btn.primary, .btn.on-night') || main.querySelector('.pcard, .item') || main.querySelector('[data-focus]');
  setFocus(focused, true);  // highlight it
  renderHeader(); renderGuide();  // the bars at the top and at the bottom
  drawHands();  // live hand drawings
}

// ---------- focus ----------
// Every highlightable item (only those in the guide while it is open).
const focusables = () => [...document.querySelectorAll('main [data-focus], header [data-focus], .overlay [data-focus]')]
  // while a window is open, only what is inside it
  .filter((e) => !document.querySelector('.overlay') || e.closest('.overlay'));

// Highlights an item. quiet: do not redraw the header.
function setFocus(el, quiet = false) {
  if (el === focused && !quiet) return;  // already highlighted
  if (focused) focused.classList.remove('is-focused');  // the old one is not highlighted any more
  focused = el;  // this is the new one
  if (el) {  // there is one
    el.classList.add('is-focused');  // change its look
    // Product cards: the highlighted card's hint changes to "Pinch to open" (Figma: Product card, State=Focused).
    document.querySelectorAll('.pcard .hint').forEach((h) => {
      const on = el.contains(h);  // the hint of the highlighted card
      h.querySelector('.icon').innerHTML = ICONS[on ? 'pinch' : 'point'];  // its icon
      // its text
      h.querySelector('.hint-text').textContent = on ? 'Highlighted · Pinch to open' : 'Point: highlight · Pinch: open';
    });
  }
  if (!quiet) renderHeader();  // the bar at the top may change too
}

// Moves the highlight to the nearest item in a direction (swipes and the control object).
function moveFocus(dir) {
  const items = focusables();  // everything that can be highlighted
  if (!focused) return setFocus(items[0]);  // nothing highlighted: the first item
  const a = focused.getBoundingClientRect();  // where the current item is
  const ax = a.left + a.width / 2, ay = a.top + a.height / 2;  // centre of the current item
  let best = null, bestScore = Infinity;  // the best one so far
  for (const el of items) {  // go through all items
    if (el === focused) continue;  // not the current one
    const b = el.getBoundingClientRect();  // where it is
    const dx = b.left + b.width / 2 - ax, dy = b.top + b.height / 2 - ay;  // from the current centre to this one
    const along = { right: dx, left: -dx, down: dy, up: -dy }[dir];  // distance in the wanted direction
    const across = dir === 'left' || dir === 'right' ? Math.abs(dy) : Math.abs(dx);  // distance sideways
    if (along <= 4) continue;  // not in that direction
    const score = along + across * 2.5;  // sideways distance counts more
    if (score < bestScore) { bestScore = score; best = el; }  // better than the others
  }
  if (best) setFocus(best);  // highlight it
}

// Highlights the item under the pointing finger.
function focusAt(x, y) {
  // Stay on the current target while the pointer is still near it: the index tip drifts as the fingers close into a pinch.
  if (focused) {
    const r = focused.getBoundingClientRect();  // where the current item is
    if (x > r.left - 24 && x < r.right + 24 && y > r.top - 24 && y < r.bottom + 24) return;  // the finger is still on it
  }
  // Snap to the nearest target within reach of the pointer (larger effective targets, Fitts's law).
  let best = null, bestD = 70;  // at most 70 px away
  for (const el of focusables()) {  // go through all items
    const r = el.getBoundingClientRect();  // where it is
    const dx = Math.max(r.left - x, 0, x - r.right), dy = Math.max(r.top - y, 0, y - r.bottom);  // distance to the box (0 inside)
    const d = Math.hypot(dx, dy);  // the straight distance
    if (d < bestD) { bestD = d; best = el; }  // closer than the others
  }
  if (best) setFocus(best);  // highlight it
}

// ---------- hub events ----------
// Connects to the hub, and connects again 2 s after it is lost.
function connect() {
  if (retired) return;  // a newer tab took over
  ws = new WebSocket(HUB_URL);  // open the connection
  ws.onmessage = (e) => handle(JSON.parse(e.data));  // every hub message
  ws.onopen = () => { document.body.dataset.hub = 'up'; scanning = false; startOrStopScan(); faceMode = btAuto = null; syncFace(); syncPhone(); tellStyle(); };  // connected: send the page's needs again
  ws.onclose = () => {  // lost
    // say it once
    if (document.body.dataset.hub === 'up') toast('warning', 'warning', 'Hub disconnected', 'Start the system with 1_START_NOVA.bat');
    document.body.dataset.hub = 'down';  // change the look of the page
    setTimeout(connect, 2000);  // try again after 2 seconds
  };
}
const send = (msg) => { if (!ws || ws.readyState !== 1) return false; ws.send(JSON.stringify(msg)); return true; };  // sends a message to the hub; false if not connected

// Handles one hub message by its type.
function handle(msg) {
  switch (msg.type) {  // look at the type of the message
    case 'frame': return onFrame(msg);  // hand position and shape
    case 'gesture': expGesture(msg); return onGesture(msg);  // pinch, fist, swipe, circle
    case 'exp_saved': return expSaved(msg);  // the experiment logger saved a result
    case 'scan': return onScan(msg);  // what the camera sees
    case 'catalog': return onCatalog();  // a product was added, changed or sold
    case 'control': return onControl(msg);  // control object in view or not
    case 'control_move': return onControlMove(msg.name);  // control object move
    case 'object_gesture': return onObjectMove(msg);  // a shape drawn with a product
    case 'gaze': return onGaze(msg);  // where the user looks
    case 'tryon': return onTryon(msg);  // try-on picture and pose
    case 'face_camera':  // the phone face camera connected or failed
      // say what happened
      return msg.state === 'error' ? toast('warning', 'camera-off', 'Phone camera not found', msg.message, 8000) : toast('live', 'camera', 'Phone camera connected', 'Face ID, expressions and eye tracking use it now.');
    case 'gaze_calibrated': return onGazeCalibrated(msg);  // eye tracking calibration finished
    case 'context': {  // new content from the context service
      const first = !state.context;  // the first one ever
      state.context = msg;  // remember it
      if ((first && state.route === 'home') || state.route === 'myHistory') render();  // draw the page again
      else if (state.route === 'home') newContext();  // new reasons, and a new order if the person has just come back
      return;  // done
    }
    case 'hand':  // a hand appeared or went away
      state.hand = msg.state;  // remember if there is a hand
      if (msg.state === 'none') { state.landmarks = null; state.pose = 'none'; cursorEl.className = ''; }  // no hand: hide the cursor
      if (state.route === 'ready') render(); else { renderHeader(); renderGuide(); drawHands(); }  // show it on the page
      return;  // done
    case 'camera':  // camera on / off / error
      state.camera = msg.state;  // remember if the camera works
      // say that there is a problem
      if (msg.state === 'error') toast('warning', 'camera-off', 'Camera problem', msg.message || 'The camera could not start.');
      render();  // draw the page again
      return readyWhenCameraOn();  // go on if the user is waiting for the camera
    case 'user':  // sign-in (Bluetooth, Face ID or guest)
      if (msg.state === 'signed_in') {  // somebody signed in
        state.user = { ...msg, name: plain(msg.name), device: plain(msg.device) };  // names made safe for the page
        state.gender = null; newEyes();  // the gender and the eyes are not known yet
        // ask the store about this account
        state.account = hasAccount() ? shop('GET', `account?user=${encodeURIComponent(state.user.userId)}`).then((a) => {
          state.gender = a.gender;  // remember the gender
          if (a.gender) { saveTheme(a.gender); renderHeader(); }  // the look this account was made with
        }, () => {}) : Promise.resolve();  // without an account there is nothing to ask
        if (['how', 'welcome', 'face', 'newAccount'].includes(state.route)) { state.signinAt = performance.now(); go('signin'); }  // on a sign-in screen: show "Signing you in"
        else render();  // only draw the page again
        readyWhenCameraOn();  // go on if the camera works
      } else if (msg.state === 'signed_out' && state.user) {  // the phone is gone
        toast('neutral', 'bluetooth', 'Phone out of range', `${state.user.name}'s phone is no longer nearby.`);  // say it
      }
      return;  // done
    case 'face': return onMood(msg);  // a new expression
    case 'face_id':  // the face was saved, or saving failed
      // it worked
      if (msg.state === 'saved') toast('live', 'check', 'Face saved', 'Next time, just look at the camera to sign in.');
      else toast('warning', 'warning', 'Face not saved', plain(msg.message));  // it did not work: say why
      return;  // done
    case 'bt_scan':  // the Bluetooth device list
      // Names come from other people's devices: never let them act as page code.
      (msg.devices || []).forEach((d) => { d.name = plain(d.name); });
      state.bt = { devices: msg.devices || [], registered: msg.registered ?? null };  // remember the phones
      if (state.route === 'welcome') render();  // redraw the phone list
      return;  // done
  }
}

// Moves from "Signing in" to "Session ready" once the camera is on.
const hasAccount = () => !!state.user && /^U\d+$/.test(state.user.userId);  // signed in with a phone or a face, not as a guest
function readyWhenCameraOn() {  // called when the camera starts and when somebody signs in
  // 01B -> 01C: the sign-in screen stays up at least 1.8 s, then moves on once the camera is on.
  if (state.route !== 'signin' || state.camera !== 'on') return;
  setTimeout(async () => {  // wait a little, so the page can be read
    await state.account;  // whether this account has a gender already
    if (state.route === 'signin') go(state.gender || (!hasAccount() && state.theme) ? 'ready' : 'style');  // asked once for an account, every time for a guest
  }, Math.max(0, 1800 - (performance.now() - state.signinAt)));  // at least 1.8 seconds in total
}

const cursorEl = document.createElement('div');  // the hand cursor on the page
cursorEl.id = 'cursor';  // its name in the style file
let lastPose = 'none';  // the last hand shape, to redraw the footer only when it changes

// The camera sends about 28 positions per second; draw the cursor at the screen's own rate in between.
let cursorAt = null, cursorTo = null, cursorTime = 0, cursorRaf = 0, cursorMsg = 0, cursorEase = 30;  // drawn position; target; last draw time; animation id; last message time; glide time (ms)
function moveCursor(x, y) {  // a new target position from the camera
  // A slow camera (dim room) leaves longer gaps, so glide for longer.
  const gap = performance.now() - cursorMsg;  // time since the last position
  cursorMsg += gap;  // remember the time of this position
  if (gap < 300) cursorEase += 0.2 * (Math.min(Math.max(gap * 0.45, 15), 60) - cursorEase);  // adapt the glide time slowly (15-60 ms)
  cursorTo = [x, y];  // the place it has to go to
  if (!cursorAt) cursorAt = [x, y];  // first position: jump there
  if (!cursorRaf) { cursorTime = performance.now(); cursorRaf = requestAnimationFrame(drawCursor); }  // start drawing
}
function drawCursor(now) {  // moves the drawn cursor part of the way to the target, every screen refresh
  cursorRaf = 0;  // this drawing has started
  if (!cursorAt) return;  // the cursor is hidden
  const k = 1 - Math.exp(-Math.max(now - cursorTime, 1) / cursorEase);  // share of the way to move now
  cursorTime = now;  // the time of this drawing
  cursorAt = cursorAt.map((v, i) => v + k * (cursorTo[i] - v));  // go a part of the way
  cursorEl.style.transform = `translate(${cursorAt[0]}px, ${cursorAt[1]}px)`;  // put it there
  if (Math.hypot(cursorTo[0] - cursorAt[0], cursorTo[1] - cursorAt[1]) > 0.3) cursorRaf = requestAnimationFrame(drawCursor);  // not there yet: again
}

// Every camera picture: move the cursor, highlight under the finger, run the screen's frame code.
function onFrame(msg) {
  state.pose = msg.pose; state.landmarks = msg.landmarks;  // remember the shape and the points
  moveStick(msg.stick);  // control object position dot
  if (handIsBusy(msg)) { cursorEl.className = ''; cursorAt = null; return; }  // the hand must be ignored now
  if (msg.cursor) {  // the hand has a place on the screen
    const r = document.getElementById('app').getBoundingClientRect();  // the size of the page
    const x = r.left + msg.cursor[0] * r.width, y = r.top + msg.cursor[1] * r.height;  // 0..1 -> page pixels
    moveCursor(x, y);  // move the cursor
    cursorEl.className = `on ${msg.pose}`;  // the cursor's look follows the hand shape
    if (msg.pose === 'point' && !msg.steady && !state.rotating) focusAt(x, y);  // pointing highlights
  } else { cursorEl.className = ''; cursorAt = null; }  // no cursor: hide it
  if (msg.pose !== lastPose) { lastPose = msg.pose; renderGuide(); }  // light up the shape in the footer
  SCREENS[state.route].frame && SCREENS[state.route].frame();  // the page's own code
  if (state.rotating) rotateByHand(msg);  // turning a 3D model
  drawHands();  // draw the hand
}

// A gesture: pinch selects, fist goes back, swipes move the highlight, a circle goes Home.
function onGesture(msg) {
  if (state.camera !== 'on' || state.route === 'signin') return;  // not possible right now
  if (cmpBlocks('hand')) return;  // the comparison test is testing another technique
  cmpAction(msg.name);  // count it in the comparison test
  if (handIsBusy() || (state.route === 'camera' && !['pinch', 'fist'].includes(msg.name))) return;  // on the camera page only pinch and fist
  if (state.rotating && msg.name !== 'fist') return;  // the hand is turning the 3D model
  if (state.route === 'tryon' && msg.name !== 'pinch') return;  // the hand is wearing the product: a fist or swipe is not meant
  switch (msg.name) {  // look at the name of the gesture
    case 'pinch':  // run the highlighted button
      if (focused) {  // something is highlighted
        const r = focused.getBoundingClientRect();  // where it is
        run(focused);  // do what it says
      }
      else toast('neutral', 'point', 'Nothing highlighted', 'Point at an item first, then pinch.');  // nothing can be selected
      break;  // done
    case 'fist': cancel(); break;  // back / cancel
    case 'swipe_left': case 'swipe_right': case 'swipe_up': case 'swipe_down':  // the four swipes
      moveFocus(msg.name.slice(6)); break;  // "swipe_left" -> "left"
    case 'circle':  // Home
      // show the first page
      if (state.started) { state.history = []; go('home'); toast('action', 'palm', 'Circle recognized', 'Back to the home page.'); }
      break;  // done
    case 'unrecognized':  // a big movement that is not a gesture
      // say what can be done
      toast('warning', 'warning', 'Gesture not recognized', 'I didn’t recognize that gesture. Try again: swipe with an open palm, point, pinch, or make a fist.');
      break;  // done
  }
}

function cancel() {  // the fist, and the control object to the left
  // Closed fist: the screen's own cancel action if it has one, otherwise go back.
  if (state.route === 'gazeCal') return ACTIONS['skip-dots']();  // also stops a calibration in progress
  if (!state.user) return back();  // from the phone list or the name back to the first screen
  if (!state.started) return;  // choosing gender: nowhere to go back to
  if (['how', 'welcome', 'face', 'signin'].includes(state.route)) return;  // sign-in screens: no going back
  if (state.rotating) return setRotating(null);  // turning a 3D model: let go of it
  if (cmp.rating) return;  // the rating card stays until it is answered
  if (document.querySelector('.overlay')) return closeGuide();  // the guide is open: close it
  const own = document.querySelector('main [data-fist]');  // a button marked as the fist action
  own ? run(own) : back();  // use that button, or go back
}

// Draws the live hand in every hand slot on the page.
function drawHands() {
  document.querySelectorAll('.hand-slot').forEach((slot) => {  // every place for a hand
    const live = !!state.landmarks;  // is there a hand
    slot.querySelector('.hand-fallback').style.opacity = live ? 0 : 1;  // hide the picture while a real hand is drawn
    drawHand(slot.querySelector('canvas'), state.landmarks, state.pose);  // draw the points
  });
}

// ---------- toasts and guide ----------
// A short message in the corner. tone: color; ic: icon; ms: how long it stays.
function toast(tone, ic, title, text, ms = 3600) {
  const el = document.createElement('div');  // a new box
  el.className = `toast ${tone}`;  // its color
  // the icon, the title and the text
  el.innerHTML = `<div class="head"><span class="tile">${icon(ic)}</span><span class="t-readout" style="color:var(--secondary)">${title}</span></div><p class="t-label">${text}</p>`;
  const box = document.getElementById('toasts');  // the corner of the page
  box.appendChild(el);  // put it there
  while (box.children.length > 3) box.firstChild.remove();  // at most 3 at a time
  setTimeout(() => el.remove(), ms);  // remove it later
}

// Opens the gesture guide over the page.
function openGuide() {
  const ov = document.createElement('div');  // a new layer over the page
  ov.className = 'overlay';  // its name in the style file
  // [icon, name, explanation] of each gesture
  const rows = [['palm', 'Open palm', 'Hold up an open hand. Swipe it left, right, up or down to move the focus. Draw a circle to go home.'],
    // the second gesture
    ['point', 'Point / hover', 'Point with your index finger to highlight what is under it. Highlighting never selects.'],
    ['pinch', 'Pinch', 'Touch your thumb and index finger to select or confirm the highlighted item.'],  // the third gesture
    ['fist', 'Closed fist', 'Hold a fist for a moment to go back or cancel.']];  // the fourth gesture
  // the title
  ov.innerHTML = `<div class="card stack gap-16" style="width:640px;padding:32px">${readout('Gesture guide')}<h2 class="t-title">How to control NOVA</h2>
    ${rows.map(([k, n, t]) => `<div class="gesture-line" style="align-items:flex-start"><span class="tile" style="flex:none">${icon(k)}</span><div><p class="t-label">${n}</p><p class="t-caption">${t}</p></div></div>`).join('')}
    <div class="grid-2" style="gap:12px">${btn('Feedback states · Pinch', 'pinch', { style: 'secondary', size: 'md', action: 'go:states' })}${btn('Close · Closed fist', 'fist', { size: 'md', action: 'close-guide', fist: true })}</div></div>`;
  document.getElementById('app').appendChild(ov);  // show it
  setFocus(focusables()[0]);  // highlight its first button
}
// Closes the gesture guide.
function closeGuide() {
  document.querySelector('.overlay')?.remove();  // remove it
  setFocus(focusables()[0]);  // highlight the first item of the page
}

// ---------- no mouse and no keyboard: only the hand, the control object and the camera ----------
// The mouse and the keyboard are switched off. Only the keys of a user test still work.
function bindFallback() {
  for (const kind of ['click', 'dblclick', 'auxclick', 'contextmenu', 'mousedown', 'mouseup', 'mouseover', 'pointerdown', 'pointerup', 'wheel']) {  // every kind of mouse event
    window.addEventListener(kind, (e) => { e.stopImmediatePropagation(); e.preventDefault(); }, { capture: true, passive: false });  // catch it first and throw it away
  }
  // The shopper uses no keyboard either: only the keys of the person running a user test work.
  window.addEventListener('keydown', (e) => {
    if (cmpKey(e) || expKey(e)) return e.preventDefault();  // the comparison test, the test keys in experiment mode
    if (!e.ctrlKey && !e.altKey && !e.metaKey && !/^F\d/.test(e.key)) e.preventDefault();  // every other key does nothing
  }, { capture: true });  // before any other code gets the key
}

// The page is designed at 1440 x 960; scale it to fit the window and centre it.
function fit() {
  const s = Math.min(innerWidth / 1440, innerHeight / 960);  // how much bigger or smaller the page has to be
  // put it in the middle
  document.getElementById('app').style.transform = `translate(${(innerWidth - 1440 * s) / 2}px, ${(innerHeight - 960 * s) / 2}px) scale(${s})`;
}

// 1_START_NOVA.bat opens a new page each time. An older one left open would react to the same hand, so it stops.
let retired = false;  // this tab was replaced by a newer one
function onlyNewestPage() {  // only one page may be used
  const pages = new BroadcastChannel('nova-pages');  // talks to the other NOVA tabs
  pages.onmessage = () => {  // a newer tab opened
    if (retired) return;  // already done
    retired = true;  // this page is not used any more
    if (ws) { ws.onclose = ws.onmessage = null; ws.close(); }  // disconnect without reconnecting
    // say where NOVA is
    document.body.innerHTML = '<div style="position:fixed;inset:0;display:grid;place-items:center;font:600 24px/32px sans-serif">NOVA is open in a newer tab. You can close this one.</div>';
  };
  pages.postMessage('new page');  // tell older tabs to stop
}

// Starts the page: load the icons, set up input, draw the first screen, connect to the hub.
async function start() {
  await loadCatalog();  // the products
  state.gazeOn = localStorage.getItem('nova-notices') !== 'off';  // on, unless this person stopped it
  await Promise.all(ICON_NAMES.map(async (n) => { ICONS[n] = await (await fetch(`assets/icon-${n}.svg`)).text(); }));  // load every icon
  document.body.appendChild(cursorEl);  // add the hand cursor
  fit(); addEventListener('resize', fit);  // fit the page now and when the window changes
  bindFallback();  // switch off the mouse and the keyboard
  onlyNewestPage();  // stop the older pages
  applyTheme();  // the look of the page
  render();  // draw the first page
  connect();  // connect to the hub
}
start();  // begin
