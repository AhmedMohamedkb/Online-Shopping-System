// 3D products: a small WebGL renderer. A product with a model.glb file (catalog/<id>/) shows that model; the others get
// a simple model of their kind, built here in code. No library and no internet are needed.
// view3d(key) makes a <canvas>; one shared WebGL canvas draws every model and is copied into each of them.
const Nova3D = (() => {
  // ---------- mesh building ----------
  // A mesh is a flat list of triangles: position (3), normal (3), color (3), glow (1) per corner.
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);  // "#rrggbb" -> [r, g, b] from 0 to 1
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];  // vector a - b
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];  // vector a + b
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];  // cross product (a vector square to both)
  const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };  // make a vector 1 long
  const sgnPow = (v, e) => Math.sign(v) * Math.abs(v) ** e;  // power that keeps the sign (for rounded boxes)
  const { sin, cos, PI } = Math;  // short names for the math functions

  class Mesh {  // collects the triangles of one model
    constructor() { this.v = []; }  // all corner numbers, 10 per corner
    // Any surface given as fn(u, v) -> [x, y, z] with u, v in 0..1.
    surf(nu, nv, fn, color, glow = 0) {
      const tint = typeof color === 'function' ? color : () => color;  // a fixed color or a color that changes over the surface
      const E = 0.004, at = [];  // small step for the normals; the grid of corners
      for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) {  // every grid point
        const u = i / nu, v = j / nv;  // the place on the grid, from 0 to 1
        const cu = Math.min(Math.max(u, 2 * E), 1 - 2 * E), cv = Math.min(Math.max(v, 2 * E), 1 - 2 * E);  // stay a little inside the edges
        const n = norm(cross(sub(fn(cu + E, cv), fn(cu - E, cv)), sub(fn(cu, cv + E), fn(cu, cv - E))));  // normal from two directions along the surface
        at.push([...fn(u, v), ...n, ...tint(u, v), glow]);  // the corner with its direction and color
      }
      const id = (i, j) => at[i * (nv + 1) + j];  // grid point (i, j)
      for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++)  // two triangles per grid square
        // add both triangles
        this.v.push(...id(i, j), ...id(i + 1, j), ...id(i + 1, j + 1), ...id(i, j), ...id(i + 1, j + 1), ...id(i, j + 1));
      return this;  // so that more shapes can be added
    }
    // Rounded box / ellipsoid: e = 1 is an ellipsoid, e near 0 is a sharp box.
    blob([x, y, z], [a, b, c], e, color, glow = 0, n = 18) {
      return this.surf(n, n * 2, (u, v) => {  // make it as a surface
        const p = (u - 0.5) * PI, t = v * 2 * PI;  // latitude and longitude
        // the point on the box
        return [x + a * sgnPow(cos(p), e) * sgnPow(cos(t), e), y + b * sgnPow(sin(p), e), z + c * sgnPow(cos(p), e) * sgnPow(sin(t), e)];
      }, color, glow);  // with this color
    }
    box([x, y, z], [a, b, c], color, glow = 0) {  // a sharp box: centre and half sizes
      const face = (o, p, q) => this.surf(1, 1, (u, v) => add([x, y, z], add(o, add(p.map((k) => k * (2 * u - 1)), q.map((k) => k * (2 * v - 1))))), color, glow);  // one flat side
      face([0, 0, c], [a, 0, 0], [0, b, 0]); face([0, 0, -c], [a, 0, 0], [0, b, 0]);  // front and back
      face([a, 0, 0], [0, b, 0], [0, 0, c]); face([-a, 0, 0], [0, b, 0], [0, 0, c]);  // right and left
      face([0, b, 0], [a, 0, 0], [0, 0, c]); face([0, -b, 0], [a, 0, 0], [0, 0, c]);  // top and bottom
      return this;  // so that more shapes can be added
    }
    // Tube with radius r (or r x r2, for a flat band) along path(t); ref: a direction never parallel to it.
    tube(n, path, r, color, { r2 = r, ref = [0, 0, 1], m = 10, glow = 0 } = {}) {
      return this.surf(n, m, (u, v) => {  // make it as a surface
        const d = norm(sub(path(u + 0.002), path(u - 0.002)));  // direction of the path here
        const s = norm(cross(d, ref)), w = cross(s, d), t = v * 2 * PI;  // two directions square to it, and the angle round it
        return add(path(u), add(s.map((k) => k * cos(t) * r), w.map((k) => k * sin(t) * r2)));  // a point on the tube's skin
      }, color, glow);  // with this color
    }
    // Spin a profile [[along, radius], ...] round the x axis, starting at `o` and facing dir (1 or -1).
    latheX(o, dir, profile, color, glow = 0) {
      const k = profile.length - 1;  // how many pieces the profile has
      return this.surf(k * 2, 28, (u, v) => {  // make it as a surface
        const f = Math.min(u * k, k - 1e-6), i = Math.floor(f), w = f - i;  // between which two profile points
        const a = profile[i][0] + (profile[i + 1][0] - profile[i][0]) * w, r = profile[i][1] + (profile[i + 1][1] - profile[i][1]) * w;  // blend them
        return add(o, [dir * a, r * cos(v * 2 * PI), r * sin(v * 2 * PI)]);  // round the axis
      }, color, glow);  // with this color
    }
    // Centre the model and scale it to a radius of 1.
    done() {
      const lo = [9, 9, 9], hi = [-9, -9, -9], v = this.v;  // the smallest and the biggest place, and all corners
      for (let i = 0; i < v.length; i += 10) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], v[i + k]); hi[k] = Math.max(hi[k], v[i + k]); }  // bounding box
      const c = lo.map((l, k) => (l + hi[k]) / 2);  // its centre
      let r = 0;  // the farthest corner from the middle
      for (let i = 0; i < v.length; i += 10) r = Math.max(r, Math.hypot(v[i] - c[0], v[i + 1] - c[1], v[i + 2] - c[2]));  // farthest corner
      for (let i = 0; i < v.length; i += 10) for (let k = 0; k < 3; k++) v[i + k] = (v[i + k] - c[k]) / r;  // move and scale every corner
      return Object.assign(new Float32Array(v), { middle: c, reach: r });  // ready for the graphics card; how it was moved and scaled
    }
  }

  // ---------- the products ----------
  function headphones({ body = '#22212e', pad = '#12121a', accent = '#8b8b9c', band = body, cup = 0.4, deep = 0.24, mic = false, cable = false, ring = 0 } = {}) {
    const m = new Mesh(), B = hex(body), P = hex(pad), A = hex(accent), W = 0.74;  // colors and half width
    const arc = (r, y = 0.1) => (t) => { const a = PI * (1 - t); return [r * cos(a), y + r * 1.02 * sin(a), 0]; };  // the headband's half circle
    m.tube(48, arc(W + 0.06), 0.035, hex(band), { r2: 0.13 });  // headband
    m.tube(40, (t) => arc(W - 0.005)(0.14 + t * 0.72), 0.05, P, { r2: 0.12 });  // soft pad under the band
    for (const s of [-1, 1]) {  // left and right side
      const x = s * (W + 0.06);  // the place of this side
      m.tube(10, (t) => [x, 0.14 - t * 0.2, 0], 0.03, A, { r2: 0.07 });                    // slider
      for (const z of [-1, 1]) m.tube(14, (t) => [x, -0.1 - sin(t * PI / 2) * 0.17, z * (0.05 + (cup + 0.02) * sin(t * PI / 2) * 0.98)], 0.026, A, { ref: [1, 0, 0] });  // yoke
      const o = [s * (W - 0.08), -0.28, 0];  // centre of the ear cup
      m.latheX(o, s, [[0, cup * 0.55], [0, cup * 0.98], [deep * 0.5, cup], [deep * 0.85, cup * 0.9], [deep, cup * 0.66], [deep, 0]], B);  // ear cup shell
      m.latheX(o, s, [[deep + 0.004, cup * 0.62], [deep + 0.02, cup * 0.56], [deep + 0.02, 0]], A, ring);  // ring on the outside
      m.latheX(o, s, [[deep + 0.022, cup * 0.4], [deep + 0.032, cup * 0.36], [deep + 0.032, 0]], B);  // centre cap
      m.surf(36, 14, (u, v) => {                                                           // ear cushion
        const a = u * 2 * PI, b = v * 2 * PI, r = cup * 0.74 + cup * 0.24 * cos(b);  // the angles, and how far from the middle
        return [o[0] - s * (0.05 - 0.08 * sin(b)), o[1] + r * cos(a), r * sin(a)];  // the point on the cushion
      }, P);  // with the color of the pad
    }
    if (mic) {  // optional microphone arm
      // the path of the arm
      const p = (t) => [-W + 0.02 + t * 0.34, -0.42 - sin(t * PI / 2) * 0.32, 0.24 + sin(t * PI / 2) * 0.52];
      m.tube(24, p, 0.022, P, { ref: [0, 1, 0.3] });  // the arm
      m.blob(p(1), [0.09, 0.055, 0.06], 0.8, P, 0, 12);  // the microphone at its end
    }
    if (cable) {  // optional curly cable
      // the curls of the cable
      m.tube(170, (t) => [-W + 0.02 + t * 0.5 + 0.05 * cos(t * 90), -0.66 - t * 0.34 + 0.05 * sin(t * 90), 0.04 * sin(t * 9)], 0.014, P, { m: 6, ref: [0.2, 0.1, 1] });
    }
    return m.done();  // the finished model
  }

  const screenTint = (a, b, c) => (u, v) => {  // a glowing screen picture: a gradient from a to b with a wave of c
    const wave = v < 0.32 + 0.12 * sin(u * 5) ? 1 : 0;  // is it inside the wave
    // mix the colors, with a lighter wave
    return [0, 1, 2].map((k) => a[k] + (b[k] - a[k]) * (u * 0.5 + v * 0.5) + wave * (c[k] - 0.3) * 0.25);
  };
  const SCREEN = screenTint(hex('#2b2160'), hex('#8a6bff'), hex('#ff9fd0'));  // the screen picture used on every product

  function laptop() {  // a laptop
    const m = new Mesh(), S = hex('#b9bcc9'), D = hex('#23232e');  // silver and dark
    m.blob([0, -0.4, 0.1], [1, 0.04, 0.66], 0.1, S, 0, 22);  // base
    for (let i = 0; i < 5; i++) for (let j = 0; j < 13; j++) m.box([-0.83 + j * 0.138, -0.352, -0.36 + i * 0.12], [0.058, 0.008, 0.048], D);  // 5 x 13 keys
    m.box([0, -0.358, 0.5], [0.28, 0.003, 0.17], hex('#9ea2b2'));  // touchpad
    const L = (x, y, z) => { const a = -0.28; return [x, -0.38 + y * cos(a) - z * sin(a), -0.55 + y * sin(a) + z * cos(a)]; };  // tilt the lid back
    m.surf(22, 44, (u, v) => { const p = (u - 0.5) * PI, t = v * 2 * PI, e = 0.1; return L(sgnPow(cos(p), e) * sgnPow(cos(t), e), 0.66 + 0.64 * sgnPow(sin(p), e), 0.03 * sgnPow(cos(p), e) * sgnPow(sin(t), e)); }, D);  // lid
    m.surf(20, 16, (u, v) => L(-0.94 + 1.88 * u, 0.08 + 1.16 * v, 0.034), SCREEN, 0.85);  // screen
    return m.done();  // the finished model
  }

  // Round plate or pin facing +z.
  const pin = (m, [x, y, z], r, h, color, glow = 0) => m.surf(3, 28, (u, v) => {
    const k = Math.round(u * 3), rr = [r, r, r * 0.9, 0][k], zz = [0, h * 0.9, h, h][k], t = v * 2 * PI;  // side, then a slightly smaller top
    return [x + rr * cos(t), y + rr * sin(t), z + zz];  // the point on the pin
  }, color, glow);  // with this color

  function phone() {  // a phone
    const m = new Mesh(), B = hex('#3b3f58'), K = hex('#101018');  // body and black
    m.blob([0, 0, 0], [0.44, 0.9, 0.05], 0.14, B, 0, 26);  // body
    m.surf(16, 24, (u, v) => [-0.395 + 0.79 * u, -0.845 + 1.69 * v, 0.053], K, 0.2);  // black glass
    m.surf(16, 24, (u, v) => [-0.375 + 0.75 * u, -0.82 + 1.64 * v, 0.056], SCREEN, 0.9);  // screen
    pin(m, [0, 0.74, 0.056], 0.03, 0.004, K);  // front camera
    for (let i = 0; i < 4; i++) m.blob([-0.27 + i * 0.18, -0.68, 0.06], [0.06, 0.06, 0.008], 0.35, hex(['#4bde9f', '#ffb238', '#ffffff', '#ff6fb5'][i]), 0.8, 10);  // 4 app icons
    m.blob([-0.2, 0.62, -0.06], [0.17, 0.2, 0.035], 0.3, hex('#4a4f6d'));  // camera bump on the back
    for (const [x, y] of [[-0.26, 0.7], [-0.26, 0.54], [-0.13, 0.62]]) m.blob([x, y, -0.1], [0.06, 0.06, 0.025], 1, K, 0, 12);  // 3 lenses
    m.box([0.445, 0.3, 0], [0.012, 0.12, 0.018], hex('#5a5f80'));  // side button
    return m.done();  // the finished model
  }

  function mouse() {  // a mouse
    const m = new Mesh(), B = hex('#3a3d55'), D = hex('#1b1c28');  // its two colors
    m.surf(26, 52, (u, v) => {  // the rounded top
      const p = (u - 0.5) * PI, t = v * 2 * PI, y = 0.36 * sgnPow(sin(p), 0.9);  // the angles, and the height
      // the point on the top
      return [0.5 * sgnPow(cos(p), 0.8) * sgnPow(cos(t), 0.85), Math.max(y, -0.1), 0.82 * sgnPow(cos(p), 0.8) * sgnPow(sin(t), 0.9)];
    }, B);  // with the main color
    m.blob([0, -0.1, 0], [0.49, 0.03, 0.8], 0.6, D);  // dark base
    const top = (z) => 0.362 * Math.max(0, 1 - Math.abs(z / 0.82) ** 2.3) ** 0.5;  // height of the top along its length
    m.tube(26, (t) => [0, top(0.1 + t * 0.6) + 0.002, 0.1 + t * 0.6], 0.011, D, { ref: [1, 0, 0] });     // line between the buttons
    m.surf(1, 30, (u, v) => [(u - 0.5) * 0.11, 0.33 + 0.1 * cos(v * 2 * PI), 0.36 + 0.1 * sin(v * 2 * PI)], hex('#a190ff'), 0.35);  // scroll wheel
    return m.done();  // the finished model
  }

  function watch() {  // a watch
    const m = new Mesh(), B = hex('#4d5066'), S = hex('#e0568f'), K = hex('#0c0c14');  // case, strap, black
    const a0 = 0.3;  // gap in the strap behind the case
    m.tube(60, (t) => { const a = a0 + t * (2 * PI - 2 * a0); return [0, 0.78 * sin(a), -0.72 + 0.72 * cos(a)]; }, 0.04, S, { r2: 0.25, ref: [1, 0, 0] });  // strap loop
    m.blob([0, 0, 0.04], [0.41, 0.48, 0.12], 0.34, B, 0, 26);  // case
    m.blob([0, 0, 0.115], [0.365, 0.435, 0.055], 0.32, K, 0.15, 24);  // black glass
    m.surf(1, 60, (u, v) => [(0.2 + 0.045 * u) * cos(v * 2 * PI), (0.2 + 0.045 * u) * sin(v * 2 * PI), 0.176], (u, v) => (v < 0.72 ? hex('#4bde9f') : hex('#27453a')), 1);  // green activity ring
    m.surf(1, 60, (u, v) => [(0.13 + 0.04 * u) * cos(v * 2 * PI), (0.13 + 0.04 * u) * sin(v * 2 * PI), 0.176], (u, v) => (v < 0.5 ? hex('#ff6fb5') : hex('#4d2237')), 1);  // pink activity ring
    for (let i = 0; i < 3; i++) m.box([-0.16 + i * 0.16, -0.32, 0.174], [0.055, 0.02, 0.002], hex('#ffffff'), 0.9);  // 3 small bars
    m.latheX([0.4, 0.14, 0.04], 1, [[0, 0.07], [0.06, 0.07], [0.07, 0.05], [0.07, 0]], hex('#8a8ea8'));  // crown
    return m.done();  // the finished model
  }

  function tv() {  // a TV
    const m = new Mesh(), D = hex('#1c1b26'), G = hex('#3a3948');  // frame and grey
    m.blob([0, 0.2, 0], [1.2, 0.69, 0.04], 0.05, D, 0, 22);  // frame
    m.surf(24, 18, (u, v) => [-1.15 + 2.3 * u, -0.43 + 1.27 * v, 0.043], SCREEN, 0.9);  // screen
    m.blob([0, 0.1, -0.06], [0.7, 0.35, 0.05], 0.3, G);  // back box
    for (const s of [-1, 1]) {  // two feet
      m.tube(8, (t) => [s * (0.66 + 0.06 * t), -0.45 - 0.22 * t, 0.16 * t], 0.03, G, { ref: [1, 0, 0] });  // the front leg
      m.tube(8, (t) => [s * (0.66 + 0.06 * t), -0.45 - 0.22 * t, -0.2 * t], 0.03, G, { ref: [1, 0, 0] });  // the back leg
      m.tube(8, (t) => [s * 0.72, -0.67, -0.24 + 0.44 * t], 0.03, G, { ref: [1, 0, 0] });  // the part on the table
    }
    return m.done();  // the finished model
  }

  function charger() {  // a charger
    const m = new Mesh(), W = hex('#eef0f6'), K = hex('#2a2b38'), G = hex('#b9bccb');  // white, black, metal
    m.blob([0, 0, 0], [0.5, 0.5, 0.44], 0.24, W, 0, 26);  // body
    m.blob([0, 0, 0.43], [0.17, 0.06, 0.03], 0.6, hex('#cdd1de'));                  // USB-C socket
    m.blob([0, 0, 0.452], [0.13, 0.035, 0.012], 0.6, K);  // socket hole
    m.blob([0.3, 0.32, 0.44], [0.03, 0.03, 0.008], 1, hex('#4bde9f'), 1, 8);  // green light
    m.blob([0, 0, -0.46], [0.36, 0.24, 0.05], 0.5, W);  // back plate
    for (const s of [-1, 1]) {  // two plug pins
      m.tube(6, (t) => [s * 0.2, 0, -0.46 - t * 0.16], 0.055, K, { ref: [1, 0, 0] });  // the dark part of the pin
      m.tube(8, (t) => [s * 0.2, 0, -0.6 - t * 0.24], 0.05, G, { ref: [1, 0, 0] });  // the metal part of the pin
      m.blob([s * 0.2, 0, -0.84], [0.05, 0.05, 0.04], 1, G, 0, 10);  // its round end
    }
    return m.done();  // the finished model
  }

  function cable() {  // a cable
    const m = new Mesh(), W = hex('#ff7fb8'), P = hex('#f4f5fa'), G = hex('#aab0c2'), R = 0.6, turns = 3;  // colors, coil radius, coil turns
    m.tube(150, (t) => { const a = -PI / 2 + t * turns * 2 * PI; return [(R + 0.03 * sin(t * 9)) * cos(a), (R + 0.03 * sin(t * 9)) * sin(a), (t - 0.5) * 0.3]; }, 0.045, W, { m: 12 });  // the coiled cable
    for (const s of [-1, 1]) {  // both ends
      const z = s * 0.15, y0 = -R - (s > 0 ? 0.03 * sin(9) : 0);  // where this end begins
      const end = (t) => [s * t * 0.55, y0 - 0.16 * t * t, z];  // the free end
      m.tube(16, end, 0.045, W, { m: 12 });  // draw the end
      const e = end(1);  // the last point
      m.blob([e[0] + s * 0.14, e[1] - 0.03, z], [0.17, 0.085, 0.06], 0.4, P);  // plug body
      m.blob([e[0] + s * 0.36, e[1] - 0.05, z], [0.08, 0.055, 0.03], 0.4, G);  // USB-C tip
    }
    return m.done();  // the finished model
  }

  // A tablet: like the phone, but wide and landscape.
  function tablet() {
    const m = new Mesh(), B = hex('#8a8ea8'), K = hex('#101018');  // silver body and black
    m.blob([0, 0, 0], [1.1, 0.78, 0.04], 0.09, B, 0, 26);  // thin wide body
    m.surf(20, 16, (u, v) => [-1.05 + 2.1 * u, -0.73 + 1.46 * v, 0.043], K, 0.2);  // black glass
    m.surf(24, 18, (u, v) => [-0.98 + 1.96 * u, -0.66 + 1.32 * v, 0.046], SCREEN, 0.9);  // screen
    pin(m, [0, 0.695, 0.044], 0.018, 0.004, hex('#3a3d55'));  // front camera
    for (let i = 0; i < 5; i++) m.blob([-0.4 + i * 0.2, -0.54, 0.05], [0.065, 0.065, 0.008], 0.35, hex(['#4bde9f', '#ffb238', '#ffffff', '#ff6fb5', '#5ec8ff'][i]), 0.8, 10);  // 5 app icons
    return m.done();  // the finished model
  }

  function speaker() {  // a speaker
    // its colors and its size
    const m = new Mesh(), B = hex('#2f7f8f'), D = hex('#1b1c28'), A = hex('#a190ff'), L = 0.95, R = 0.42;
    m.latheX([-L, 0, 0], 1, [[0, R * 0.9], [0.06, R], [2 * L - 0.06, R], [2 * L, R * 0.9]], B);  // the round body
    for (let i = 1; i < 16; i++) m.latheX([-L + i * 0.119, 0, 0], 1, [[0, R + 0.001], [0.012, R + 0.012], [0.024, R + 0.001]], hex('#27697a'));   // fabric ribs
    for (const s of [-1, 1]) {  // both ends
      // the round plate at the end
      m.latheX([s * L, 0, 0], s, [[0, R * 0.92], [0.05, R * 0.86], [0.02, R * 0.72], [0.0, R * 0.3], [0.04, R * 0.2], [0.05, 0]], D);
      m.latheX([s * L, 0, 0], s, [[0.052, R * 0.2], [0.056, R * 0.14], [0.056, 0]], A, 0.4);  // the small light in the middle
    }
    // three buttons on the top
    for (let i = 0; i < 3; i++) m.blob([-0.24 + i * 0.24, R + 0.005, 0.06], [0.07, 0.025, 0.06], 0.6, D, 0, 10);
    for (const s of [-1, 1]) m.blob([s * 0.55, -R - 0.02, 0], [0.14, 0.05, 0.2], 0.5, D, 0, 10);  // two feet
    return m.done();  // the finished model
  }

  function powerbank() {  // a power bank
    const m = new Mesh(), B = hex('#4d5bd6'), K = hex('#12121a'), G = hex('#b9bccb');  // its colors
    m.blob([0, 0, 0], [0.48, 0.92, 0.17], 0.24, B, 0, 26);  // the body
    m.blob([0, 0, 0.165], [0.4, 0.82, 0.012], 0.2, hex('#5f6df0'));  // the lighter front
    // four small lights, three of them are on
    for (let i = 0; i < 4; i++) m.blob([-0.18 + i * 0.12, -0.6, 0.18], [0.03, 0.03, 0.008], 1, hex(i < 3 ? '#4bde9f' : '#2b336e'), i < 3 ? 1 : 0.2, 10);
    m.blob([0, 0.93, 0], [0.13, 0.015, 0.045], 0.6, K);  // the first socket
    m.blob([0.26, 0.93, 0], [0.09, 0.013, 0.04], 0.4, G);  // the second socket
    m.surf(4, 4, (u, v) => [-0.02 - 0.1 * u + 0.12 * v, 0.28 - 0.3 * u, 0.18], hex('#ffd24a'), 0.8);       // lightning sign
    // the lower half of the flash sign
    m.surf(4, 4, (u, v) => [0.06 - 0.1 * u + 0.12 * v * (1 - u), 0.02 - 0.3 * u, 0.18], hex('#ffd24a'), 0.8);
    return m.done();  // the finished model
  }

  function gamepad() {  // a game controller
    const m = new Mesh(), B = hex('#eceef6'), D = hex('#23232e'), K = hex('#12121a');  // its colors
    m.blob([0, 0.08, 0], [0.78, 0.4, 0.17], 0.62, B, 0, 26);  // the body
    for (const s of [-1, 1]) {  // the left and the right side
      m.tube(22, (t) => [s * (0.6 + 0.22 * sin(t * PI / 2)), 0.08 - 0.78 * t, -0.03 * t], 0.24, B, { r2: 0.17, ref: [1, 0, 0], m: 18 });   // grips
      m.blob([s * 0.82, -0.7, -0.03], [0.17, 0.19, 0.24], 1, B, 0, 14);  // the end of the handle
      m.blob([s * 0.5, 0.46, -0.04], [0.2, 0.06, 0.1], 0.6, D, 0, 12);                                                                       // shoulder buttons
      pin(m, [s * 0.27, -0.12, 0.13], 0.17, 0.05, hex('#c9ccda'));  // the ring of the stick
      pin(m, [s * 0.27, -0.12, 0.16], 0.075, 0.09, K); m.blob([s * 0.27, -0.12, 0.27], [0.12, 0.12, 0.035], 0.8, K, 0, 14);                  // sticks
    }
    // the cross with four directions
    m.box([-0.52, 0.16, 0.18], [0.14, 0.045, 0.025], D); m.box([-0.52, 0.16, 0.18], [0.045, 0.14, 0.025], D);
    // the four round buttons
    [[0, 0.12, '#4bde9f'], [0.12, 0, '#ff6f7d'], [-0.12, 0, '#5ec8ff'], [0, -0.12, '#ffb238']].forEach(([x, y, c]) => m.blob([0.52 + x, 0.16 + y, 0.185], [0.052, 0.052, 0.03], 1, hex(c), 0.4, 12));
    // the touch area and the button in the middle
    m.blob([0, 0.2, 0.165], [0.16, 0.09, 0.015], 0.4, D); m.blob([0, 0.02, 0.17], [0.045, 0.045, 0.015], 1, hex('#a190ff'), 0.8, 10);
    return m.done();  // the finished model
  }

  // which function makes which kind
  const BUILD = { phone, laptop, mouse, watch, tv, charger, cable, tablet, speaker, powerbank, gamepad, headphones: () => headphones({ body: '#2d2a45', accent: '#a190ff', cup: 0.42 }) };
  const FLAT = new Set(['mouse']);  // seen from above at the start

  // ---------- drawing ----------
  let gl = null, glCanvas = null, loc = null;  // WebGL, its hidden canvas, shader input locations
  const buffers = {};  // model data already sent to the graphics card
  const MAX = 1400;  // size of the hidden canvas

  function init() {  // sets up WebGL and the shaders; false if WebGL is missing
    glCanvas = document.createElement('canvas');  // a canvas that is not on the page
    glCanvas.width = glCanvas.height = MAX;  // its size
    // the 3D tool of the browser
    gl = glCanvas.getContext('webgl', { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) return false;  // 3D does not work here
    const compile = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s)); return s; };  // compile one shader
    const prog = gl.createProgram();  // the program for the graphics card
    // Vertex shader: turns each corner with the rotation uR, then a simple perspective.
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, `
      attribute vec3 aP, aN; attribute vec4 aC; attribute vec2 aU; uniform mat3 uR; uniform float uA, uZ; varying vec3 vN, vP; varying vec4 vC; varying vec2 vU;
      void main() { vec3 q = uR * aP * uZ; vP = q; vN = uR * aN; vC = aC; vU = aU; float z = q.z - 3.6;
        float f = uA > 1. ? 2.75 / uA : 2.75; gl_Position = vec4(q.x * f, q.y * f * uA, -1.01 * z - .2, -z); }`));
    // Fragment shader: light from the top left, a fill light, a shine, and a colored rim; glow parts are lit by themselves.
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, `
      precision mediump float; varying vec3 vN, vP; varying vec4 vC; varying vec2 vU; uniform vec3 uGlow; uniform sampler2D uM; uniform float uT;
      void main() { vec3 n = normalize(vN), e = normalize(vec3(0., 0., 3.6) - vP); if (dot(n, e) < 0.) n = -n;
        vec3 l = normalize(vec3(-.5, .9, .8)), h = normalize(l + e);
        float d = max(dot(n, l), 0.), s = pow(max(dot(n, h), 0.), 42.), rim = pow(1. - max(dot(n, e), 0.), 3.);
        float fill = max(dot(n, normalize(vec3(.9, -.1, .4))), 0.);
        vec3 k = uT > .5 ? vC.rgb * texture2D(uM, vU).rgb : vC.rgb;
        vec3 c = k * (.42 + .26 * n.y * .5 + .75 * d + .22 * fill) + vec3(.34) * s + uGlow * rim * .55;
        gl_FragColor = vec4(mix(c, k * 1.08, vC.a), 1.); }`));
    gl.linkProgram(prog);  // join both shaders
    // it did not work: stop and say why
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(prog));
    gl.useProgram(prog);  // use this program
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.SCISSOR_TEST); gl.clearColor(0, 0, 0, 0);  // hide back parts; clear to see-through
    loc = { p: gl.getAttribLocation(prog, 'aP'), n: gl.getAttribLocation(prog, 'aN'), c: gl.getAttribLocation(prog, 'aC'),  // where each shader input lives
      // the turn, the shape of the picture, the size and the glow
      R: gl.getUniformLocation(prog, 'uR'), A: gl.getUniformLocation(prog, 'uA'), Z: gl.getUniformLocation(prog, 'uZ'), G: gl.getUniformLocation(prog, 'uGlow'),
      // the place in the picture, and if there is one
      u: gl.getAttribLocation(prog, 'aU'), T: gl.getUniformLocation(prog, 'uT') };
    [loc.p, loc.n, loc.c].forEach((a) => gl.enableVertexAttribArray(a));  // switch on the three inputs
    return true;  // 3D works
  }

  // What a key is drawn with: a product's own file, or the built-in model of its kind ("watch" is also a key).
  const kindOf = (key) => (product(key) || {}).kind || key;
  function parts(key) {  // finds what has to be drawn
    const p = product(key);  // the product
    if (p && p.glb) {  // it has its own file
      const own = files[key] ||= { at: 0 };  // what is known about this file
      if (own.at !== p.glb) {  // not loaded yet, or a new file
        own.at = p.glb;  // remember which file it is
        // read it in the background
        loadGlb(`catalog/${key}/model.glb?${p.glb}`, p).then((list) => { own.parts = list; }, (err) => { own.parts = null; own.error = err.message; console.warn(`${key}/model.glb: ${err.message}`); });
      }
      if (own.parts) return own.parts;  // until then (or if it cannot be read): the built-in model
    }
    return builtin(kindOf(key));  // the simple model of its kind
  }
  const files = {};  // product id -> { at: the file's time, parts, error }

  function builtin(kind) {  // the mesh built in code, on the graphics card
    if (!buffers[kind]) {  // it was not made yet
      if (!BUILD[kind]) return null;  // this kind has no model
      const data = BUILD[kind]();  // make it
      buffers[kind] = [{ b: gl.createBuffer(), n: data.length / 10 }];  // a place on the graphics card
      gl.bindBuffer(gl.ARRAY_BUFFER, buffers[kind][0].b);  // use this place
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);  // copy the model there
    }
    return buffers[kind];  // give it back
  }

  // ---------- GLB files (glTF 2.0) ----------
  // Reads the meshes, colors and color pictures of a .glb and returns parts to draw: [{ b, n, tex }], 12 numbers per
  // corner: position, normal, color, glow, picture position. The model is moved to the middle and scaled to fit.
  const READ = { 5120: [Int8Array, 127], 5121: [Uint8Array, 255], 5122: [Int16Array, 32767], 5123: [Uint16Array, 65535], 5125: [Uint32Array, 1], 5126: [Float32Array, 1] };
  const WIDE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };  // how many numbers each type has
  const KNOWN = /^(KHR_materials_|KHR_mesh_quantization$|KHR_texture_transform$)/;  // extensions that change little here

  async function readGlb(buf) {  // reads the file into lists of numbers
    const d = new DataView(buf);  // a tool to read single numbers
    // every .glb file starts with these letters
    if (d.getUint32(0, true) !== 0x46546c67) throw Error('this is not a .glb file');
    let at = 12, json, bin;  // the place in the file, and its two parts
    while (at < d.getUint32(8, true)) {  // the two chunks: text and numbers
      const n = d.getUint32(at, true), type = d.getUint32(at + 4, true);  // the length and the type of this part
      if (type === 0x4e4f534a) json = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, at + 8, n)));  // the text
      else if (type === 0x004e4942) bin = buf.slice(at + 8, at + 8 + n);  // the numbers
      at += 8 + n;  // go to the next part
    }
    const odd = (json.extensionsRequired || []).filter((e) => !KNOWN.test(e));  // what the file needs and we do not know
    if (odd.length) throw Error(`it uses ${odd.join(', ')}. Export it again without compression`);  // stop and say what it is
    const values = (i) => {  // one list of numbers of the file
      // where the list is and what is in it
      const a = json.accessors[i], v = json.bufferViews[a.bufferView], [Kind, top] = READ[a.componentType], w = WIDE[a.type], size = Kind.BYTES_PER_ELEMENT;
      if (!v || a.sparse) throw Error('it has a kind of list this viewer cannot read');  // it cannot be read
      // the distance between two rows, the start and the result
      const step = v.byteStride || w * size, from = (v.byteOffset || 0) + (a.byteOffset || 0), out = new Float32Array(a.count * w);
      for (let k = 0; k < a.count; k++) {  // go through the rows
        // read one row
        const row = (from + k * step) % size ? new Kind(bin.slice(from + k * step, from + k * step + w * size)) : new Kind(bin, from + k * step, w);
        // write it as normal numbers
        for (let j = 0; j < w; j++) out[k * w + j] = a.normalized ? Math.max(row[j] / top, -1) : row[j];
      }
      return out;  // give back the list
    };
    const times = (a, b) => { const o = []; for (let c = 0; c < 4; c++) for (let q = 0; q < 4; q++) o.push(a[q] * b[c * 4] + a[4 + q] * b[c * 4 + 1] + a[8 + q] * b[c * 4 + 2] + a[12 + q] * b[c * 4 + 3]); return o; };  // 4x4, column by column
    const place = (n) => {  // where a node puts its children
      if (n.matrix) return n.matrix;  // it is written in the file already
      // the turn, the size and the place
      const [i, j, k, w] = n.rotation || [0, 0, 0, 1], [sx, sy, sz] = n.scale || [1, 1, 1], [tx, ty, tz] = n.translation || [0, 0, 0];
      // put them together
      return [(1 - 2 * (j * j + k * k)) * sx, 2 * (i * j + k * w) * sx, 2 * (i * k - j * w) * sx, 0, 2 * (i * j - k * w) * sy, (1 - 2 * (i * i + k * k)) * sy, 2 * (j * k + i * w) * sy, 0,
        // the last part of it
        2 * (i * k + j * w) * sz, 2 * (j * k - i * w) * sz, (1 - 2 * (i * i + j * j)) * sz, 0, tx, ty, tz, 1];
    };
    const groups = new Map();  // material number -> lists of corner numbers
    // A screen is often saved as light, not as color: then its light is what is shown, and it glows.
    const lit = (mat) => {
      // is its own color black
      const look = mat.pbrMetallicRoughness || {}, dark = (look.baseColorFactor || [1, 1, 1]).slice(0, 3).every((v) => v < 0.1);
      // the light counts only then
      return !!mat.emissiveTexture && (mat.emissiveFactor || [0, 0, 0]).some((v) => v > 0.1) && (dark || !look.baseColorTexture || look.baseColorTexture.index === mat.emissiveTexture.index);
    };
    const visit = (i, m0) => {  // goes through the parts of the model
      const node = json.nodes[i], m = times(m0, place(node));  // this part and its place
      for (const p of node.mesh === undefined ? [] : json.meshes[node.mesh].primitives) {  // go through its surfaces
        if ((p.mode ?? 4) !== 4 || p.attributes.POSITION === undefined) continue;  // triangles only
        // its material and its color
        const mat = (json.materials || [])[p.material] || {}, look = mat.pbrMetallicRoughness || ((mat.extensions || {}).KHR_materials_pbrSpecularGlossiness || {}), tint = look.baseColorFactor || look.diffuseFactor || [1, 1, 1, 1];
        if (mat.alphaMode === 'BLEND' && tint[3] < 0.3) continue;  // clear glass
        // the places and the directions of the corners
        const pos = values(p.attributes.POSITION), nor = p.attributes.NORMAL === undefined ? null : values(p.attributes.NORMAL);
        // the places in the picture, and the order of the corners
        const uv = p.attributes.TEXCOORD_0 === undefined ? null : values(p.attributes.TEXCOORD_0), idx = p.indices === undefined ? null : values(p.indices);
        const glow = lit(mat) ? 1 : 0, c = glow ? [1, 1, 1] : tint.slice(0, 3).map((v) => v ** (1 / 2.2));  // file colors are linear
        // the place of a corner in the whole model
        const P = (k) => [0, 1, 2].map((q) => m[q] * pos[k * 3] + m[4 + q] * pos[k * 3 + 1] + m[8 + q] * pos[k * 3 + 2] + m[12 + q]);
        // its direction in the whole model
        const N = (k) => norm([0, 1, 2].map((q) => m[q] * nor[k * 3] + m[4 + q] * nor[k * 3 + 1] + m[8 + q] * nor[k * 3 + 2]));
        // the number of corners, and the room for them
        const count = idx ? idx.length : pos.length / 3, out = new Float32Array(count * 12);
        groups.set(p.material, [...(groups.get(p.material) || []), out]);  // add it to its material
        for (let k = 0; k + 2 < count; k += 3) {  // go through the triangles
          // its three corners, and its direction if the file has none
          const tri = [k, k + 1, k + 2].map((q) => (idx ? idx[q] : q)), at3 = tri.map(P), flat = nor ? null : norm(cross(sub(at3[1], at3[0]), sub(at3[2], at3[0])));
          // write all numbers of the corner
          tri.forEach((q, s) => { const o = (k + s) * 12; out.set(at3[s], o); out.set(flat || N(q), o + 3); out.set(c, o + 6); out[o + 9] = glow; if (uv) { out[o + 10] = uv[q * 2]; out[o + 11] = uv[q * 2 + 1]; } });
        }
      }
      (node.children || []).forEach((k) => visit(k, m));  // then go through the parts below it
    };
    // the scene, and a place that changes nothing
    const scene = (json.scenes || [])[json.scene || 0], one = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
    (scene ? scene.nodes : json.nodes.map((_, i) => i)).forEach((i) => visit(i, one));  // begin with the parts at the top
    const picture = async (i) => {  // a material's color picture, as a canvas with sides 2^n (what WebGL wants)
      // the material and its picture
      const mat = (json.materials || [])[i] || {}, look = mat.pbrMetallicRoughness || {}, spec = (mat.extensions || {}).KHR_materials_pbrSpecularGlossiness || {}, ref = lit(mat) ? mat.emissiveTexture : look.baseColorTexture || spec.diffuseTexture;
      if (!ref) return null;  // it has no picture
      // where the picture is in the file
      const img = json.images[json.textures[ref.index].source], v = img && json.bufferViews[img.bufferView];
      if (!v) return null;  // it is not in the file
      // open the picture
      const bmp = await createImageBitmap(new Blob([new Uint8Array(bin, v.byteOffset || 0, v.byteLength)], { type: img.mimeType }));
      // make its sides fit for the graphics card
      const side = (n) => Math.min(1024, 2 ** Math.round(Math.log2(n))), cv = Object.assign(document.createElement('canvas'), { width: side(bmp.width), height: side(bmp.height) });
      cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height);  // draw it in the new size
      return cv;  // give it back
    };
    const list = [];  // the finished parts
    for (const [i, some] of groups) {  // one list of corners for each material
      const v = new Float32Array(some.reduce((n, a) => n + a.length, 0));  // room for all corners
      let from = 0;  // where the next list begins
      for (const a of some) { v.set(a, from); from += a.length; }  // copy one list after the other
      if (v.length) list.push({ v, picture: await picture(i) });  // keep it if it is not empty
    }
    if (!list.length) throw Error('it has no 3D shape in it');  // the file is empty
    return list;  // give back the parts
  }

  // Some files lie on their side: product.json can say how to turn them, in degrees round x, then y, then z.
  function turnModel(list, [x, y, z]) {
    const R = mul(rz(z * PI / 180), mul(ry(y * PI / 180), rx(x * PI / 180)));  // all three turns together
    // turns one corner
    const at = (v, k) => { const p = [v[k], v[k + 1], v[k + 2]]; for (let q = 0; q < 3; q++) v[k + q] = R[q * 3] * p[0] + R[q * 3 + 1] * p[1] + R[q * 3 + 2] * p[2]; };
    for (const { v } of list) for (let k = 0; k < v.length; k += 12) { at(v, k); at(v, k + 3); }  // positions and normals
  }

  // Moves the model to the middle and scales it like the built-in ones, so the cards and the try-on fit every product.
  function fitModel(list, kind) {
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];  // the smallest and the biggest place
    // look at every corner
    for (const { v } of list) for (let k = 0; k < v.length; k += 12) for (let q = 0; q < 3; q++) { lo[q] = Math.min(lo[q], v[k + q]); hi[q] = Math.max(hi[q], v[k + q]); }
    let far = 0;  // the farthest corner from the middle, so nothing leaves the picture while it turns
    // look at every corner
    for (const { v } of list) for (let k = 0; k < v.length; k += 12) far = Math.max(far, Math.hypot(v[k] - (lo[0] + hi[0]) / 2, v[k + 1] - (lo[1] + hi[1]) / 2, v[k + 2] - (lo[2] + hi[2]) / 2));
    const size = sub(hi, lo), head = kind === 'headphones';  // its size, and is it for the head
    const scale = head ? 1.52 / (size[1] || 1) : kind === 'watch' ? 1.7 / (size[1] || 1) : 1 / Math.max(far, 1e-9);  // headphones: as tall as the built-in ones, so the cups are at the ears
    // move and scale every corner
    for (const { v } of list) for (let k = 0; k < v.length; k += 12) for (let q = 0; q < 3; q++) v[k + q] = (v[k + q] - (lo[q] + hi[q]) / 2) * scale;
  }

  async function loadGlb(url, { kind, turn = [0, 0, 0] }) {  // loads one product
    const list = await readGlb(await (await fetch(url)).arrayBuffer());  // read its file
    if (turn.some(Boolean)) turnModel(list, turn);  // turn it if product.json says so
    fitModel(list, kind);  // move it to the middle
    let width = 0;  // how far it goes left and right now
    // look at every corner
    for (const { v } of list) for (let k = 0; k < v.length; k += 12) width = Math.max(width, 2 * Math.abs(v[k]));
    const lo = [9, 9, 9], hi = [-9, -9, -9];  // the smallest and the biggest place
    // look at every corner
    for (const { v } of list) for (let k = 0; k < v.length; k += 12) for (let q = 0; q < 3; q++) { lo[q] = Math.min(lo[q], v[k + q]); hi[q] = Math.max(hi[q], v[k + q]); }
    const longest = Math.max(...sub(hi, lo));  // its longest side
    return Object.assign(list.map(({ v, picture }) => {  // send every part to the graphics card
      // a place for it, and the number of corners
      const part = { b: gl.createBuffer(), n: v.length / 12, file: true, tex: null };
      gl.bindBuffer(gl.ARRAY_BUFFER, part.b); gl.bufferData(gl.ARRAY_BUFFER, v, gl.STATIC_DRAW);  // copy the corners
      if (picture) {  // it has a picture
        part.tex = gl.createTexture();  // a place for the picture
        gl.bindTexture(gl.TEXTURE_2D, part.tex);  // use this place
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, picture);  // copy the picture
        gl.generateMipmap(gl.TEXTURE_2D);  // make smaller copies of it
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);  // use them when the model is small
      }
      return part;  // this part is ready
    }), { width, longest });  // remember the sizes too
  }

  function drawPart(p) {  // draws one part
    const step = p.file ? 48 : 40;  // bytes per corner
    gl.bindBuffer(gl.ARRAY_BUFFER, p.b);  // use its corners
    gl.vertexAttribPointer(loc.p, 3, gl.FLOAT, false, step, 0);  // where the places are
    gl.vertexAttribPointer(loc.n, 3, gl.FLOAT, false, step, 12);  // where the directions are
    gl.vertexAttribPointer(loc.c, 4, gl.FLOAT, false, step, 24);  // where the colors are
    // where the picture is
    if (p.tex) { gl.enableVertexAttribArray(loc.u); gl.vertexAttribPointer(loc.u, 2, gl.FLOAT, false, step, 40); gl.bindTexture(gl.TEXTURE_2D, p.tex); } else gl.disableVertexAttribArray(loc.u);
    gl.uniform1f(loc.T, p.tex ? 1 : 0);  // is there a picture
    gl.drawArrays(gl.TRIANGLES, 0, p.n);  // draw the triangles
  }

  // What a tried-on product is worn on: the shape of a head or an arm, in the same measures as the built-in model. It is
  // drawn first and without color, so it hides the far ear cup and the back of the strap, as the real one would.
  const WORN = {
    headphones: (m) => m.blob([0, -0.3, 0.16], [0.6, 0.88, 0.7], 1, [0, 0, 0], 0, 20),  // a head
    watch: (m) => m.surf(1, 40, (u, v) => [4 * (2 * u - 1), 0.64 * sin(v * 2 * PI), -0.62 + 0.46 * cos(v * 2 * PI)], [0, 0, 0]),  // a long tube through the strap
  };
  const worn = {};  // the shapes that were made already
  function wornOn(kind) {  // makes the head or the arm
    if (!worn[kind]) {  // not made yet
      const like = BUILD[kind](), m = WORN[kind](new Mesh());  // the simple model and the new shape
      // the same place and size as the model
      for (let i = 0; i < m.v.length; i += 10) for (let q = 0; q < 3; q++) m.v[i + q] = (m.v[i + q] - like.middle[q]) / like.reach;
      worn[kind] = { b: gl.createBuffer(), n: m.v.length / 10 };  // a place on the graphics card
      // copy it there
      gl.bindBuffer(gl.ARRAY_BUFFER, worn[kind].b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(m.v), gl.STATIC_DRAW);
    }
    return worn[kind];  // give it back
  }

  const mul = (a, b) => [0, 1, 2].flatMap((r) => [0, 1, 2].map((c) => a[r * 3] * b[c] + a[r * 3 + 1] * b[3 + c] + a[r * 3 + 2] * b[6 + c]));  // a x b
  const rx = (a) => [1, 0, 0, 0, cos(a), -sin(a), 0, sin(a), cos(a)];  // turn round x
  const ry = (a) => [cos(a), 0, sin(a), 0, 1, 0, -sin(a), 0, cos(a)];  // turn round y
  const rz = (a) => [cos(a), -sin(a), 0, sin(a), cos(a), 0, 0, 0, 1];  // turn round z
  const ownFile = (key) => !!(files[key] && files[key].parts);  // drawn from its own file
  const tilt = (key) => mul(rx(FLAT.has(kindOf(key)) && !ownFile(key) ? 0.95 : 0.22), ry(kindOf(key) === 'charger' && !ownFile(key) ? 2.5 : 0));  // starting view (the charger shows its pins)

  const turned = {};  // key -> { R, zoom } once somebody has turned the big model by hand
  const pose = (key, t) => turned[key] || (turned[key] = { R: mul(tilt(key), ry(-0.5 + t)), zoom: 1 });  // the model's turn (starts where the sway is)
  const spin = () => 0.5 + 0.6 * sin(performance.now() / 1500);  // sway, so the front stays in view
  // Turn around the screen's own axes, so any orientation can be reached. Angles in radians.
  function rotate(key, yaw, pitch, roll = 0) {
    const p = pose(key, spin());  // how it is turned now
    let R = mul(rz(roll), mul(ry(yaw), mul(rx(pitch), p.R)));  // add the new turn to the old one
    const a = norm(R.slice(0, 3)), b0 = R.slice(3, 6), d = a[0] * b0[0] + a[1] * b0[1] + a[2] * b0[2];  // keep it a clean rotation
    const b = norm(sub(b0, a.map((k) => k * d)));  // make the second direction square to the first
    p.R = [...a, ...b, ...cross(a, b)];  // the third direction follows from them
  }
  // AR try-on: the hand sets the turn of the model drawn over the camera picture (canvas with data-ar).
  const arPose = {};  // key -> rotation from the hand
  const setPose = (key, R) => { arPose[key] = R; };  // called when a hand or a head is seen
  const zoom = (key, f) => { const p = pose(key, spin()); p.zoom = Math.min(1.8, Math.max(0.6, p.zoom * f)); };  // zoom between 0.6 and 1.8
  const reset = (key) => { delete turned[key]; };  // back to the swaying start view

  // Headphones that are closed in their file are opened to the width of a head while they are worn.
  function openUp(key, R) {
    const own = kindOf(key) === 'headphones' && files[key] && files[key].parts;  // the headphones have their own file
    const w = own ? Math.min(1.5, Math.max(1, 1.56 / (own.width || 1.56))) : 1;  // how much wider they have to be
    return R.map((v, i) => (i % 3 === 0 ? v * w : v));  // only left and right
  }

  function draw(cv, glow) {  // draws one model into one page canvas
    const key = cv.dataset.model, w0 = cv.clientWidth, h0 = cv.clientHeight;  // the product and the size on the page
    const list = w0 && h0 && parts(key);  // what to draw
    if (!list) return;  // hidden, or nothing to draw
    const k = Math.min(window.devicePixelRatio || 1, 2, MAX / Math.max(w0, h0));  // pixel density, limited
    const w = Math.round(w0 * k), h = Math.round(h0 * k);  // the size in pixels
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }  // change it only when it is different
    const mine = cv.dataset.big !== undefined && turned[key];  // the big model was turned by hand
    const ar = cv.dataset.ar !== undefined && arPose[key];  // the try-on model follows the hand
    const R = ar ? openUp(key, ar) : (mine ? mine.R : mul(tilt(key), ry(-0.5 + spin())));  // which rotation to use
    gl.viewport(0, 0, w, h); gl.scissor(0, 0, w, h);  // draw in the bottom-left w x h of the hidden canvas
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);  // empty the picture
    gl.uniformMatrix3fv(loc.R, false, [R[0], R[3], R[6], R[1], R[4], R[7], R[2], R[5], R[8]]);  // WebGL wants it column by column
    gl.uniform1f(loc.A, w / h); gl.uniform1f(loc.Z, mine ? mine.zoom : 1); gl.uniform3fv(loc.G, glow);  // aspect, zoom, rim color
    if (ar && WORN[kindOf(key)]) { gl.colorMask(false, false, false, false); drawPart(wornOn(kindOf(key))); gl.colorMask(true, true, true, true); }  // the head or the arm hides what is behind it
    list.forEach(drawPart);  // draw every part
    const ctx = cv.getContext('2d');  // the drawing on the page
    ctx.clearRect(0, 0, w, h);  // empty it
    ctx.drawImage(glCanvas, 0, MAX - h, w, h, 0, 0, w, h);  // copy the drawing into the page canvas
  }

  function frame() {  // every screen refresh: draw all 3D canvases on the page
    const list = document.querySelectorAll('canvas.p3d');  // every 3D model on the page
    if (list.length) {  // there is at least one
      const glow = hex((getComputedStyle(document.body).getPropertyValue('--glow').trim() || '#a190ff').slice(0, 7));  // the style's glow color
      list.forEach((cv) => draw(cv, glow));  // draw them all
    }
    requestAnimationFrame(frame);  // again next refresh
  }

  let ok = false;  // whether 3D works
  try { ok = init(); } catch (err) { console.error('3D is not available:', err); }  // try to start, and say why if it fails
  if (ok) requestAnimationFrame(frame);  // start drawing
  return { ok, rotate, zoom, reset, setPose, shapes: new Set(Object.keys(BUILD)), kindOf, problem: (key) => (files[key] || {}).error, // how wide a canvas must be, in lengths of the product's longest side, for it to look as long as it is
    // how many centimetres one unit is
    perUnit: (key) => { const own = files[key] && files[key].parts; return 2.62 / ((own && own.longest) || 1.9); },
    ready: (key) => !!(files[key] || {}).parts };  // what other files can use
})();

// The 3D model of a product or category; its flat drawing is the fallback when WebGL is missing.
function view3d(key, style = '', { big = false } = {}) {
  const p = product(key);  // the product
  if (Nova3D.ok && ((p && p.glb) || Nova3D.shapes.has(Nova3D.kindOf(key)))) return `<canvas class="p3d" data-model="${key}"${big ? ' data-big' : ''} style="${style}"></canvas>`;  // a 3D canvas
  const item = p;  // the flat picture is needed
  return `<img src="${item ? item.ill : ''}" style="${style}" alt="">`;  // a flat picture instead
}
