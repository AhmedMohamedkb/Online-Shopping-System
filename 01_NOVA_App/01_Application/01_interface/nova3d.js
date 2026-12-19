// 3D products: a small WebGL renderer with the models built in code, so it needs no library, files or internet.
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
  const { sin, cos, PI } = Math;

  class Mesh {
    constructor() { this.v = []; }  // all corner numbers, 10 per corner
    // Any surface given as fn(u, v) -> [x, y, z] with u, v in 0..1.
    surf(nu, nv, fn, color, glow = 0) {
      const tint = typeof color === 'function' ? color : () => color;  // a fixed color or a color that changes over the surface
      const E = 0.004, at = [];  // small step for the normals; the grid of corners
      for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) {  // every grid point
        const u = i / nu, v = j / nv;
        const cu = Math.min(Math.max(u, 2 * E), 1 - 2 * E), cv = Math.min(Math.max(v, 2 * E), 1 - 2 * E);  // stay a little inside the edges
        const n = norm(cross(sub(fn(cu + E, cv), fn(cu - E, cv)), sub(fn(cu, cv + E), fn(cu, cv - E))));  // normal from two directions along the surface
        at.push([...fn(u, v), ...n, ...tint(u, v), glow]);
      }
      const id = (i, j) => at[i * (nv + 1) + j];  // grid point (i, j)
      for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++)  // two triangles per grid square
        this.v.push(...id(i, j), ...id(i + 1, j), ...id(i + 1, j + 1), ...id(i, j), ...id(i + 1, j + 1), ...id(i, j + 1));
      return this;
    }
    // Rounded box / ellipsoid: e = 1 is an ellipsoid, e near 0 is a sharp box.
    blob([x, y, z], [a, b, c], e, color, glow = 0, n = 18) {
      return this.surf(n, n * 2, (u, v) => {
        const p = (u - 0.5) * PI, t = v * 2 * PI;  // latitude and longitude
        return [x + a * sgnPow(cos(p), e) * sgnPow(cos(t), e), y + b * sgnPow(sin(p), e), z + c * sgnPow(cos(p), e) * sgnPow(sin(t), e)];
      }, color, glow);
    }
    box([x, y, z], [a, b, c], color, glow = 0) {  // a sharp box: centre and half sizes
      const face = (o, p, q) => this.surf(1, 1, (u, v) => add([x, y, z], add(o, add(p.map((k) => k * (2 * u - 1)), q.map((k) => k * (2 * v - 1))))), color, glow);  // one flat side
      face([0, 0, c], [a, 0, 0], [0, b, 0]); face([0, 0, -c], [a, 0, 0], [0, b, 0]);  // front and back
      face([a, 0, 0], [0, b, 0], [0, 0, c]); face([-a, 0, 0], [0, b, 0], [0, 0, c]);  // right and left
      face([0, b, 0], [a, 0, 0], [0, 0, c]); face([0, -b, 0], [a, 0, 0], [0, 0, c]);  // top and bottom
      return this;
    }
    // Tube with radius r (or r x r2, for a flat band) along path(t); ref: a direction never parallel to it.
    tube(n, path, r, color, { r2 = r, ref = [0, 0, 1], m = 10, glow = 0 } = {}) {
      return this.surf(n, m, (u, v) => {
        const d = norm(sub(path(u + 0.002), path(u - 0.002)));  // direction of the path here
        const s = norm(cross(d, ref)), w = cross(s, d), t = v * 2 * PI;  // two directions square to it, and the angle round it
        return add(path(u), add(s.map((k) => k * cos(t) * r), w.map((k) => k * sin(t) * r2)));  // a point on the tube's skin
      }, color, glow);
    }
    // Spin a profile [[along, radius], ...] round the x axis, starting at `o` and facing dir (1 or -1).
    latheX(o, dir, profile, color, glow = 0) {
      const k = profile.length - 1;
      return this.surf(k * 2, 28, (u, v) => {
        const f = Math.min(u * k, k - 1e-6), i = Math.floor(f), w = f - i;  // between which two profile points
        const a = profile[i][0] + (profile[i + 1][0] - profile[i][0]) * w, r = profile[i][1] + (profile[i + 1][1] - profile[i][1]) * w;  // blend them
        return add(o, [dir * a, r * cos(v * 2 * PI), r * sin(v * 2 * PI)]);  // round the axis
      }, color, glow);
    }
    // Centre the model and scale it to a radius of 1.
    done() {
      const lo = [9, 9, 9], hi = [-9, -9, -9], v = this.v;
      for (let i = 0; i < v.length; i += 10) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], v[i + k]); hi[k] = Math.max(hi[k], v[i + k]); }  // bounding box
      const c = lo.map((l, k) => (l + hi[k]) / 2);  // its centre
      let r = 0;
      for (let i = 0; i < v.length; i += 10) r = Math.max(r, Math.hypot(v[i] - c[0], v[i + 1] - c[1], v[i + 2] - c[2]));  // farthest corner
      for (let i = 0; i < v.length; i += 10) for (let k = 0; k < 3; k++) v[i + k] = (v[i + k] - c[k]) / r;  // move and scale every corner
      return new Float32Array(v);  // ready for the graphics card
    }
  }

  // ---------- the products ----------
  function headphones({ body = '#22212e', pad = '#12121a', accent = '#8b8b9c', band = body, cup = 0.4, deep = 0.24, mic = false, cable = false, ring = 0 } = {}) {
    const m = new Mesh(), B = hex(body), P = hex(pad), A = hex(accent), W = 0.74;  // colors and half width
    const arc = (r, y = 0.1) => (t) => { const a = PI * (1 - t); return [r * cos(a), y + r * 1.02 * sin(a), 0]; };  // the headband's half circle
    m.tube(48, arc(W + 0.06), 0.035, hex(band), { r2: 0.13 });  // headband
    m.tube(40, (t) => arc(W - 0.005)(0.14 + t * 0.72), 0.05, P, { r2: 0.12 });  // soft pad under the band
    for (const s of [-1, 1]) {  // left and right side
      const x = s * (W + 0.06);
      m.tube(10, (t) => [x, 0.14 - t * 0.2, 0], 0.03, A, { r2: 0.07 });                    // slider
      for (const z of [-1, 1]) m.tube(14, (t) => [x, -0.1 - sin(t * PI / 2) * 0.17, z * (0.05 + (cup + 0.02) * sin(t * PI / 2) * 0.98)], 0.026, A, { ref: [1, 0, 0] });  // yoke
      const o = [s * (W - 0.08), -0.28, 0];  // centre of the ear cup
      m.latheX(o, s, [[0, cup * 0.55], [0, cup * 0.98], [deep * 0.5, cup], [deep * 0.85, cup * 0.9], [deep, cup * 0.66], [deep, 0]], B);  // ear cup shell
      m.latheX(o, s, [[deep + 0.004, cup * 0.62], [deep + 0.02, cup * 0.56], [deep + 0.02, 0]], A, ring);  // ring on the outside
      m.latheX(o, s, [[deep + 0.022, cup * 0.4], [deep + 0.032, cup * 0.36], [deep + 0.032, 0]], B);  // centre cap
      m.surf(36, 14, (u, v) => {                                                           // ear cushion
        const a = u * 2 * PI, b = v * 2 * PI, r = cup * 0.74 + cup * 0.24 * cos(b);
        return [o[0] - s * (0.05 - 0.08 * sin(b)), o[1] + r * cos(a), r * sin(a)];
      }, P);
    }
    if (mic) {  // optional microphone arm
      const p = (t) => [-W + 0.02 + t * 0.34, -0.42 - sin(t * PI / 2) * 0.32, 0.24 + sin(t * PI / 2) * 0.52];
      m.tube(24, p, 0.022, P, { ref: [0, 1, 0.3] });
      m.blob(p(1), [0.09, 0.055, 0.06], 0.8, P, 0, 12);
    }
    if (cable) {  // optional curly cable
      m.tube(170, (t) => [-W + 0.02 + t * 0.5 + 0.05 * cos(t * 90), -0.66 - t * 0.34 + 0.05 * sin(t * 90), 0.04 * sin(t * 9)], 0.014, P, { m: 6, ref: [0.2, 0.1, 1] });
    }
    return m.done();
  }

  const screenTint = (a, b, c) => (u, v) => {  // a glowing screen picture: a gradient from a to b with a wave of c
    const wave = v < 0.32 + 0.12 * sin(u * 5) ? 1 : 0;
    return [0, 1, 2].map((k) => a[k] + (b[k] - a[k]) * (u * 0.5 + v * 0.5) + wave * (c[k] - 0.3) * 0.25);
  };
  const SCREEN = screenTint(hex('#2b2160'), hex('#8a6bff'), hex('#ff9fd0'));  // the screen picture used on every product

  function laptop() {
    const m = new Mesh(), S = hex('#b9bcc9'), D = hex('#23232e');  // silver and dark
    m.blob([0, -0.4, 0.1], [1, 0.04, 0.66], 0.1, S, 0, 22);  // base
    for (let i = 0; i < 5; i++) for (let j = 0; j < 13; j++) m.box([-0.83 + j * 0.138, -0.352, -0.36 + i * 0.12], [0.058, 0.008, 0.048], D);  // 5 x 13 keys
    m.box([0, -0.358, 0.5], [0.28, 0.003, 0.17], hex('#9ea2b2'));  // touchpad
    const L = (x, y, z) => { const a = -0.28; return [x, -0.38 + y * cos(a) - z * sin(a), -0.55 + y * sin(a) + z * cos(a)]; };  // tilt the lid back
    m.surf(22, 44, (u, v) => { const p = (u - 0.5) * PI, t = v * 2 * PI, e = 0.1; return L(sgnPow(cos(p), e) * sgnPow(cos(t), e), 0.66 + 0.64 * sgnPow(sin(p), e), 0.03 * sgnPow(cos(p), e) * sgnPow(sin(t), e)); }, D);  // lid
    m.surf(20, 16, (u, v) => L(-0.94 + 1.88 * u, 0.08 + 1.16 * v, 0.034), SCREEN, 0.85);  // screen
    return m.done();
  }

  // Round plate or pin facing +z.
  const pin = (m, [x, y, z], r, h, color, glow = 0) => m.surf(3, 28, (u, v) => {
    const k = Math.round(u * 3), rr = [r, r, r * 0.9, 0][k], zz = [0, h * 0.9, h, h][k], t = v * 2 * PI;  // side, then a slightly smaller top
    return [x + rr * cos(t), y + rr * sin(t), z + zz];
  }, color, glow);

  function phone() {
    const m = new Mesh(), B = hex('#3b3f58'), K = hex('#101018');  // body and black
    m.blob([0, 0, 0], [0.44, 0.9, 0.05], 0.14, B, 0, 26);  // body
    m.surf(16, 24, (u, v) => [-0.395 + 0.79 * u, -0.845 + 1.69 * v, 0.053], K, 0.2);  // black glass
    m.surf(16, 24, (u, v) => [-0.375 + 0.75 * u, -0.82 + 1.64 * v, 0.056], SCREEN, 0.9);  // screen
    pin(m, [0, 0.74, 0.056], 0.03, 0.004, K);  // front camera
    for (let i = 0; i < 4; i++) m.blob([-0.27 + i * 0.18, -0.68, 0.06], [0.06, 0.06, 0.008], 0.35, hex(['#4bde9f', '#ffb238', '#ffffff', '#ff6fb5'][i]), 0.8, 10);  // 4 app icons
    m.blob([-0.2, 0.62, -0.06], [0.17, 0.2, 0.035], 0.3, hex('#4a4f6d'));  // camera bump on the back
    for (const [x, y] of [[-0.26, 0.7], [-0.26, 0.54], [-0.13, 0.62]]) m.blob([x, y, -0.1], [0.06, 0.06, 0.025], 1, K, 0, 12);  // 3 lenses
    m.box([0.445, 0.3, 0], [0.012, 0.12, 0.018], hex('#5a5f80'));  // side button
    return m.done();
  }

  function mouse() {
    const m = new Mesh(), B = hex('#3a3d55'), D = hex('#1b1c28');
    m.surf(26, 52, (u, v) => {  // the rounded top
      const p = (u - 0.5) * PI, t = v * 2 * PI, y = 0.36 * sgnPow(sin(p), 0.9);
      return [0.5 * sgnPow(cos(p), 0.8) * sgnPow(cos(t), 0.85), Math.max(y, -0.1), 0.82 * sgnPow(cos(p), 0.8) * sgnPow(sin(t), 0.9)];
    }, B);
    m.blob([0, -0.1, 0], [0.49, 0.03, 0.8], 0.6, D);  // dark base
    const top = (z) => 0.362 * Math.max(0, 1 - Math.abs(z / 0.82) ** 2.3) ** 0.5;  // height of the top along its length
    m.tube(26, (t) => [0, top(0.1 + t * 0.6) + 0.002, 0.1 + t * 0.6], 0.011, D, { ref: [1, 0, 0] });     // line between the buttons
    m.surf(1, 30, (u, v) => [(u - 0.5) * 0.11, 0.33 + 0.1 * cos(v * 2 * PI), 0.36 + 0.1 * sin(v * 2 * PI)], hex('#a190ff'), 0.35);  // scroll wheel
    return m.done();
  }

  function watch() {
    const m = new Mesh(), B = hex('#4d5066'), S = hex('#e0568f'), K = hex('#0c0c14');  // case, strap, black
    const a0 = 0.3;  // gap in the strap behind the case
    m.tube(60, (t) => { const a = a0 + t * (2 * PI - 2 * a0); return [0, 0.78 * sin(a), -0.72 + 0.72 * cos(a)]; }, 0.04, S, { r2: 0.25, ref: [1, 0, 0] });  // strap loop
    m.blob([0, 0, 0.04], [0.41, 0.48, 0.12], 0.34, B, 0, 26);  // case
    m.blob([0, 0, 0.115], [0.365, 0.435, 0.055], 0.32, K, 0.15, 24);  // black glass
    m.surf(1, 60, (u, v) => [(0.2 + 0.045 * u) * cos(v * 2 * PI), (0.2 + 0.045 * u) * sin(v * 2 * PI), 0.176], (u, v) => (v < 0.72 ? hex('#4bde9f') : hex('#27453a')), 1);  // green activity ring
    m.surf(1, 60, (u, v) => [(0.13 + 0.04 * u) * cos(v * 2 * PI), (0.13 + 0.04 * u) * sin(v * 2 * PI), 0.176], (u, v) => (v < 0.5 ? hex('#ff6fb5') : hex('#4d2237')), 1);  // pink activity ring
    for (let i = 0; i < 3; i++) m.box([-0.16 + i * 0.16, -0.32, 0.174], [0.055, 0.02, 0.002], hex('#ffffff'), 0.9);  // 3 small bars
    m.latheX([0.4, 0.14, 0.04], 1, [[0, 0.07], [0.06, 0.07], [0.07, 0.05], [0.07, 0]], hex('#8a8ea8'));  // crown
    return m.done();
  }

  function tv() {
    const m = new Mesh(), D = hex('#1c1b26'), G = hex('#3a3948');  // frame and grey
    m.blob([0, 0.2, 0], [1.2, 0.69, 0.04], 0.05, D, 0, 22);  // frame
    m.surf(24, 18, (u, v) => [-1.15 + 2.3 * u, -0.43 + 1.27 * v, 0.043], SCREEN, 0.9);  // screen
    m.blob([0, 0.1, -0.06], [0.7, 0.35, 0.05], 0.3, G);  // back box
    for (const s of [-1, 1]) {  // two feet
      m.tube(8, (t) => [s * (0.66 + 0.06 * t), -0.45 - 0.22 * t, 0.16 * t], 0.03, G, { ref: [1, 0, 0] });
      m.tube(8, (t) => [s * (0.66 + 0.06 * t), -0.45 - 0.22 * t, -0.2 * t], 0.03, G, { ref: [1, 0, 0] });
      m.tube(8, (t) => [s * 0.72, -0.67, -0.24 + 0.44 * t], 0.03, G, { ref: [1, 0, 0] });
    }
    return m.done();
  }

  function charger() {
    const m = new Mesh(), W = hex('#eef0f6'), K = hex('#2a2b38'), G = hex('#b9bccb');  // white, black, metal
    m.blob([0, 0, 0], [0.5, 0.5, 0.44], 0.24, W, 0, 26);  // body
    m.blob([0, 0, 0.43], [0.17, 0.06, 0.03], 0.6, hex('#cdd1de'));                  // USB-C socket
    m.blob([0, 0, 0.452], [0.13, 0.035, 0.012], 0.6, K);  // socket hole
    m.blob([0.3, 0.32, 0.44], [0.03, 0.03, 0.008], 1, hex('#4bde9f'), 1, 8);  // green light
    m.blob([0, 0, -0.46], [0.36, 0.24, 0.05], 0.5, W);  // back plate
    for (const s of [-1, 1]) {  // two plug pins
      m.tube(6, (t) => [s * 0.2, 0, -0.46 - t * 0.16], 0.055, K, { ref: [1, 0, 0] });
      m.tube(8, (t) => [s * 0.2, 0, -0.6 - t * 0.24], 0.05, G, { ref: [1, 0, 0] });
      m.blob([s * 0.2, 0, -0.84], [0.05, 0.05, 0.04], 1, G, 0, 10);
    }
    return m.done();
  }

  function cable() {
    const m = new Mesh(), W = hex('#ff7fb8'), P = hex('#f4f5fa'), G = hex('#aab0c2'), R = 0.6, turns = 3;  // colors, coil radius, coil turns
    m.tube(150, (t) => { const a = -PI / 2 + t * turns * 2 * PI; return [(R + 0.03 * sin(t * 9)) * cos(a), (R + 0.03 * sin(t * 9)) * sin(a), (t - 0.5) * 0.3]; }, 0.045, W, { m: 12 });  // the coiled cable
    for (const s of [-1, 1]) {  // both ends
      const z = s * 0.15, y0 = -R - (s > 0 ? 0.03 * sin(9) : 0);
      const end = (t) => [s * t * 0.55, y0 - 0.16 * t * t, z];  // the free end
      m.tube(16, end, 0.045, W, { m: 12 });
      const e = end(1);
      m.blob([e[0] + s * 0.14, e[1] - 0.03, z], [0.17, 0.085, 0.06], 0.4, P);  // plug body
      m.blob([e[0] + s * 0.36, e[1] - 0.05, z], [0.08, 0.055, 0.03], 0.4, G);  // USB-C tip
    }
    return m.done();
  }

  const BUILD = { phone, laptop, mouse, watch, tv, charger, cable, headphones: () => headphones({ body: '#2d2a45', accent: '#a190ff', cup: 0.42 }) };  // product id -> model builder
  const FLAT = new Set(['mouse']);  // seen from above at the start

  // ---------- drawing ----------
  let gl = null, glCanvas = null, loc = null;  // WebGL, its hidden canvas, shader input locations
  const buffers = {};  // model data already sent to the graphics card
  const MAX = 1400;  // size of the hidden canvas

  function init() {  // sets up WebGL and the shaders; false if WebGL is missing
    glCanvas = document.createElement('canvas');
    glCanvas.width = glCanvas.height = MAX;
    gl = glCanvas.getContext('webgl', { alpha: true, antialias: true, premultipliedAlpha: true });
    if (!gl) return false;
    const compile = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s)); return s; };  // compile one shader
    const prog = gl.createProgram();
    // Vertex shader: turns each corner with the rotation uR, then a simple perspective.
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, `
      attribute vec3 aP, aN; attribute vec4 aC; uniform mat3 uR; uniform float uA, uZ; varying vec3 vN, vP; varying vec4 vC;
      void main() { vec3 q = uR * aP * uZ; vP = q; vN = uR * aN; vC = aC; float z = q.z - 3.6;
        float f = uA > 1. ? 2.75 / uA : 2.75; gl_Position = vec4(q.x * f, q.y * f * uA, -1.01 * z - .2, -z); }`));
    // Fragment shader: light from the top left, a fill light, a shine, and a colored rim; glow parts are lit by themselves.
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, `
      precision mediump float; varying vec3 vN, vP; varying vec4 vC; uniform vec3 uGlow;
      void main() { vec3 n = normalize(vN), e = normalize(vec3(0., 0., 3.6) - vP); if (dot(n, e) < 0.) n = -n;
        vec3 l = normalize(vec3(-.5, .9, .8)), h = normalize(l + e);
        float d = max(dot(n, l), 0.), s = pow(max(dot(n, h), 0.), 42.), rim = pow(1. - max(dot(n, e), 0.), 3.);
        float fill = max(dot(n, normalize(vec3(.9, -.1, .4))), 0.);
        vec3 c = vC.rgb * (.42 + .26 * n.y * .5 + .75 * d + .22 * fill) + vec3(.34) * s + uGlow * rim * .55;
        gl_FragColor = vec4(mix(c, vC.rgb * 1.08, vC.a), 1.); }`));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(prog));
    gl.useProgram(prog);
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.SCISSOR_TEST); gl.clearColor(0, 0, 0, 0);  // hide back parts; clear to see-through
    loc = { p: gl.getAttribLocation(prog, 'aP'), n: gl.getAttribLocation(prog, 'aN'), c: gl.getAttribLocation(prog, 'aC'),  // where each shader input lives
      R: gl.getUniformLocation(prog, 'uR'), A: gl.getUniformLocation(prog, 'uA'), Z: gl.getUniformLocation(prog, 'uZ'), G: gl.getUniformLocation(prog, 'uGlow') };
    [loc.p, loc.n, loc.c].forEach((a) => gl.enableVertexAttribArray(a));
    return true;
  }

  function buffer(key) {  // the model's data on the graphics card (built the first time)
    if (!buffers[key]) {
      const data = BUILD[key]();
      buffers[key] = { b: gl.createBuffer(), n: data.length / 10 };  // n = number of corners
      gl.bindBuffer(gl.ARRAY_BUFFER, buffers[key].b);
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    }
    return buffers[key];
  }

  // 3x3 rotations, row by row
  const mul = (a, b) => [0, 1, 2].flatMap((r) => [0, 1, 2].map((c) => a[r * 3] * b[c] + a[r * 3 + 1] * b[3 + c] + a[r * 3 + 2] * b[6 + c]));  // a x b
  const rx = (a) => [1, 0, 0, 0, cos(a), -sin(a), 0, sin(a), cos(a)];  // turn round x
  const ry = (a) => [cos(a), 0, sin(a), 0, 1, 0, -sin(a), 0, cos(a)];  // turn round y
  const rz = (a) => [cos(a), -sin(a), 0, sin(a), cos(a), 0, 0, 0, 1];  // turn round z
  const tilt = (key) => mul(rx(FLAT.has(key) ? 0.95 : 0.22), ry(key === 'charger' ? 2.5 : 0));  // starting view (the charger shows its pins)

  const turned = {};  // key -> { R, zoom } once somebody has turned the big model by hand
  const pose = (key, t) => turned[key] || (turned[key] = { R: mul(tilt(key), ry(-0.5 + t)), zoom: 1 });  // the model's turn (starts where the sway is)
  const spin = () => 0.5 + 0.6 * sin(performance.now() / 1500);  // sway, so the front stays in view
  // Turn around the screen's own axes, so any orientation can be reached. Angles in radians.
  function rotate(key, yaw, pitch, roll = 0) {
    const p = pose(key, spin());
    let R = mul(rz(roll), mul(ry(yaw), mul(rx(pitch), p.R)));  // add the new turn to the old one
    const a = norm(R.slice(0, 3)), b0 = R.slice(3, 6), d = a[0] * b0[0] + a[1] * b0[1] + a[2] * b0[2];  // keep it a clean rotation
    const b = norm(sub(b0, a.map((k) => k * d)));
    p.R = [...a, ...b, ...cross(a, b)];
  }
  // AR try-on: the hand sets the turn of the model drawn over the camera picture (canvas with data-ar).
  const arPose = {};  // key -> rotation from the hand
  const setPose = (key, R) => { arPose[key] = R; };
  const zoom = (key, f) => { const p = pose(key, spin()); p.zoom = Math.min(1.8, Math.max(0.6, p.zoom * f)); };  // zoom between 0.6 and 1.8
  const reset = (key) => { delete turned[key]; };  // back to the swaying start view

  function draw(cv, glow) {  // draws one model into one page canvas
    const key = cv.dataset.model, w0 = cv.clientWidth, h0 = cv.clientHeight;
    if (!BUILD[key] || !w0 || !h0) return;  // unknown model or hidden canvas
    const k = Math.min(window.devicePixelRatio || 1, 2, MAX / Math.max(w0, h0));  // pixel density, limited
    const w = Math.round(w0 * k), h = Math.round(h0 * k);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const { b, n } = buffer(key);
    const mine = cv.dataset.big !== undefined && turned[key];  // the big model was turned by hand
    const ar = cv.dataset.ar !== undefined && arPose[key];  // the try-on model follows the hand
    const R = ar || (mine ? mine.R : mul(tilt(key), ry(-0.5 + spin())));  // which rotation to use
    gl.viewport(0, 0, w, h); gl.scissor(0, 0, w, h);  // draw in the bottom-left w x h of the hidden canvas
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.vertexAttribPointer(loc.p, 3, gl.FLOAT, false, 40, 0);  // position: 3 numbers at byte 0 of each 40-byte corner
    gl.vertexAttribPointer(loc.n, 3, gl.FLOAT, false, 40, 12);  // normal
    gl.vertexAttribPointer(loc.c, 4, gl.FLOAT, false, 40, 24);  // color + glow
    gl.uniformMatrix3fv(loc.R, false, [R[0], R[3], R[6], R[1], R[4], R[7], R[2], R[5], R[8]]);  // WebGL wants it column by column
    gl.uniform1f(loc.A, w / h); gl.uniform1f(loc.Z, mine ? mine.zoom : 1); gl.uniform3fv(loc.G, glow);  // aspect, zoom, rim color
    gl.drawArrays(gl.TRIANGLES, 0, n);
    const ctx = cv.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(glCanvas, 0, MAX - h, w, h, 0, 0, w, h);  // copy the drawing into the page canvas
  }

  function frame() {  // every screen refresh: draw all 3D canvases on the page
    const list = document.querySelectorAll('canvas.p3d');
    if (list.length) {
      const glow = hex((getComputedStyle(document.body).getPropertyValue('--glow').trim() || '#a190ff').slice(0, 7));  // the style's glow color
      list.forEach((cv) => draw(cv, glow));
    }
    requestAnimationFrame(frame);  // again next refresh
  }

  // Mouse or touch: drag turns, Shift + drag (or the right button) rolls, the wheel zooms.
  let drag = null;  // the drag in progress
  addEventListener('pointerdown', (e) => {  // start dragging on the 3D viewer
    const v = e.target.closest && e.target.closest('.viewer');
    if (v) { drag = { key: v.dataset.model, x: e.clientX, y: e.clientY, roll: e.button === 2 }; e.preventDefault(); }
  });
  addEventListener('pointermove', (e) => {  // turn while dragging
    if (!drag) return;
    const dx = (e.clientX - drag.x) / 120, dy = (e.clientY - drag.y) / 120;  // movement -> angle
    drag.x = e.clientX; drag.y = e.clientY;
    drag.roll || e.shiftKey ? rotate(drag.key, 0, 0, -dx) : rotate(drag.key, dx, dy);
  });
  addEventListener('pointerup', () => { drag = null; });  // stop dragging
  addEventListener('contextmenu', (e) => { if (e.target.closest('.viewer')) e.preventDefault(); });  // no right-click menu on the viewer
  addEventListener('wheel', (e) => { const v = e.target.closest && e.target.closest('.viewer'); if (v) { e.preventDefault(); zoom(v.dataset.model, e.deltaY < 0 ? 1.08 : 0.93); } }, { passive: false });  // wheel zooms

  let ok = false;  // whether 3D works
  try { ok = init(); } catch (err) { console.error('3D is not available:', err); }
  if (ok) requestAnimationFrame(frame);  // start drawing
  return { ok, rotate, zoom, reset, setPose, models: Object.keys(BUILD) };  // what other files can use
})();

// The 3D model of a product or category; its flat drawing is the fallback when WebGL is missing.
function view3d(key, style = '', { big = false } = {}) {
  if (Nova3D.ok && Nova3D.models.includes(key)) return `<canvas class="p3d" data-model="${key}"${big ? ' data-big' : ''} style="${style}"></canvas>`;  // a 3D canvas
  const item = PRODUCTS.find((p) => p.id === key) || CATEGORIES.find((c) => c.id === key);
  return `<img src="${item ? item.ill : ''}" style="${style}" alt="">`;  // a flat picture instead
}
