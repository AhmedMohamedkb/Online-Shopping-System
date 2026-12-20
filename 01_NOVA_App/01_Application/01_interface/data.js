// The 9 products in the store. Prices (EGP) and details are examples for the prototype: edit them here.
// `cat` is what the product camera reports (see object_finder.py); here every product is its own kind.
const PRODUCTS = [
  { id: 'phone', name: 'Phone', price: 14999, summary: 'Big bright screen, great camera',  // id, name, price, one-line summary
    overview: 'A fast smartphone with a big, bright screen and a camera for day and night.',  // text on the product page
    specs: [['Screen', '6.5 inch'], ['Storage', '128 GB'], ['Battery', 'All day']] },  // [label, value] pairs
  { id: 'laptop', name: 'Laptop', price: 27999, summary: 'Light and fast, for study and work',
    overview: 'A thin, light laptop for studying, working and watching films.',
    specs: [['Screen', '15.6 inch'], ['Memory', '16 GB'], ['Storage', '512 GB']] },
  { id: 'mouse', name: 'Mouse', price: 499, summary: 'Wireless and comfortable',
    overview: 'A wireless mouse that fits your hand and works on any desk.',
    specs: [['Connection', 'Wireless'], ['Buttons', '3'], ['Battery', 'Months of use']] },
  { id: 'watch', name: 'Smart Watch', price: 3499, summary: 'Health, sport and messages',
    overview: 'Counts your steps, checks your heart rate and shows your messages.',
    specs: [['Screen', '1.8 inch touch'], ['Health', 'Heart rate, sleep'], ['Water', 'Splash proof']] },
  { id: 'tv', name: 'TV', price: 18999, summary: '55-inch 4K smart TV',
    overview: 'A 55-inch 4K smart TV for films, series and games.',
    specs: [['Screen', '55 inch'], ['Picture', '4K'], ['Smart apps', 'Built in']] },
  { id: 'headphones', name: 'Headphones', price: 2499, summary: 'Wireless with deep sound',
    overview: 'Soft over-ear wireless headphones with deep, clear sound.',
    specs: [['Connection', 'Bluetooth'], ['Battery', '30 hours'], ['Fit', 'Over-ear']] },
  { id: 'charger', name: 'Charger Head', price: 599, summary: 'Fast USB-C wall charger',
    overview: 'A small wall charger that fills your phone quickly.',
    specs: [['Power', '25 W'], ['Port', 'USB-C'], ['Works with', 'Phones, watches']] },
  { id: 'cable', name: 'Charger Cable', price: 249, summary: 'Strong USB-C cable',
    overview: 'A strong USB-C cable for charging and moving files.',
    specs: [['Length', '1 metre'], ['Ends', 'USB-C to USB-C'], ['Charging', 'Fast']] },
  { id: 'tablet', name: 'Tablet', price: 9999, summary: 'Big screen for films and notes',  // the ninth product
    overview: 'A light tablet for watching films, reading and taking notes.',  // text on the product page
    specs: [['Screen', '11 inch'], ['Storage', '128 GB'], ['Battery', '10 hours']] },  // [label, value] pairs
].map((p) => ({ ...p, cat: p.id, brand: 'NOVA', type: p.name, tagline: p.summary, ill: 'assets/logo-mark.svg' }));  // add the extra fields the screens use

const CATEGORIES = PRODUCTS.map((p) => ({ id: p.id, name: p.name, sub: p.summary, lead: p.summary, ill: p.ill }));  // one category per product
const POPULAR = ['phone', 'laptop', 'watch', 'headphones'];  // products shown as "popular"
const SEARCH_SUGGESTIONS = ['phone', 'laptop', 'watch', 'charger'];  // quick search buttons

const product = (id) => PRODUCTS.find((p) => p.id === id);  // find a product by its id
const egp = (n) => 'EGP ' + n.toLocaleString('en-US');  // format a price, e.g. "EGP 14,999"
