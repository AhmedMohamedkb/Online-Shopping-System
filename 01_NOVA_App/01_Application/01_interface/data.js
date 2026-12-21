// The store's products. They are not written here: each one is a folder in catalog/ (see 02_services/store.py), and the
// admin page (admin.html) adds and changes them. loadCatalog() runs before the first screen and after every change.
const PRODUCTS = [];  // {id, name, brand, kind, price, summary, overview, specs, stock, glb, photo}
const KINDS = {};  // kind of device -> {id, name, section}
const CATEGORIES = [], POPULAR = ['phone', 'laptop', 'watch', 'headphones'], SEARCH_SUGGESTIONS = ['phone', 'laptop', 'watch', 'charger'];  // for the detailed Figma screens in app.js
const SECTIONS = [];  // the store's sections that have products, in order

async function loadCatalog() {  // called at the start and when the products change
  const c = await (await fetch('api/products')).json();  // ask the store for the products
  PRODUCTS.splice(0, Infinity, ...c.products.map((p) => ({ ...p, cat: p.id, type: p.name, tagline: p.summary, brand: p.brand || 'NOVA', ill: p.photo ? `catalog/${p.id}/photo.jpg?${p.photo}` : 'assets/logo-mark.svg' })));  // same list, new content
  // the short list used on some screens
  CATEGORIES.splice(0, Infinity, ...PRODUCTS.map((p) => ({ id: p.id, name: p.name, sub: p.summary, lead: p.summary, ill: p.ill })));
  for (const k of c.kinds) KINDS[k.id] = k;  // remember every kind by its id
  // only the sections that have a product
  SECTIONS.splice(0, Infinity, ...c.sections.filter((s) => PRODUCTS.some((p) => sectionOf(p) === s)));
}
const sectionOf = (p) => (KINDS[p.kind] || {}).section;  // the section a product is in

const product = (id) => PRODUCTS.find((p) => p.id === id);  // find a product by its id
const egp = (n) => `EGP ${Number(n).toLocaleString('en-US')}`;  // a price with thousands separators

// One request to the store (hub.py). Throws an Error with a text that can be shown.
async function shop(method, path, body) {
  const raw = body instanceof Blob;  // is it a file
  // send the request; X-NOVA shows that it comes from our own page
  const r = await fetch(`api/${path}`, { method, headers: { 'X-NOVA': '1' }, body: body === undefined ? undefined : raw ? body : JSON.stringify(body) });
  const data = await r.json();  // read the answer
  if (!r.ok) throw Error(data.error || 'The store did not answer.');  // the store refused: stop with its text
  return data;  // give back the answer
}
