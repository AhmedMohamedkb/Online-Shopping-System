// NOVA signature: the 21 tracked hand points drawn live as a constellation.
// Amber fingertips (thumb + index) = ready to pinch; when they meet, the "nova" flare shows.
const HAND_LINKS = [[0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10], [10, 11], [11, 12],  // pairs of points joined by a bone
  // the rest of the lines between the hand points
  [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [0, 17], [17, 18], [18, 19], [19, 20]];

function drawHand(canvas, landmarks, pose) {  // draws the hand on a canvas; landmarks: 21 [x, y] (0..1); pose: hand shape name
  const dpr = window.devicePixelRatio || 1;  // screen pixel density, for a sharp drawing
  const w = canvas.clientWidth, h = canvas.clientHeight;  // canvas size on the page
  if (canvas.width !== Math.round(w * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); }  // match the real pixel size
  const ctx = canvas.getContext('2d');  // the 2D drawing tool
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);  // draw in page units
  ctx.clearRect(0, 0, w, h);  // clear the last drawing
  if (!landmarks) return;  // no hand: leave it empty

  // Fit the hand's bounding box into the canvas, keeping its proportions (the camera is 4:3).
  const pts = landmarks.map(([x, y]) => [x * 4, y * 3]);  // undo the 0..1 squashing
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);  // all x values and all y values
  const minX = Math.min(...xs), minY = Math.min(...ys);  // top-left of the hand
  const bw = Math.max(...xs) - minX || 1, bh = Math.max(...ys) - minY || 1;  // hand width and height
  const s = Math.min((w * 0.82) / bw, (h * 0.82) / bh);  // scale so it fills 82% of the canvas
  const ox = (w - bw * s) / 2, oy = (h - bh * s) / 2;  // offset to centre it
  const P = pts.map(([x, y]) => [ox + (x - minX) * s, oy + (y - minY) * s]);  // final positions on the canvas

  ctx.lineWidth = 2.5; ctx.strokeStyle = 'rgba(161,144,255,.95)'; ctx.lineCap = 'round';  // bone line style
  for (const [a, b] of HAND_LINKS) { ctx.beginPath(); ctx.moveTo(...P[a]); ctx.lineTo(...P[b]); ctx.stroke(); }  // draw every bone
  P.forEach(([x, y], i) => {  // draw every joint
    const tip = i === 4 || i === 8;  // thumb tip or index tip
    if (tip) { ctx.fillStyle = 'rgba(255,178,56,.28)'; ctx.beginPath(); ctx.arc(x, y, 15, 0, 7); ctx.fill(); }  // amber halo round the pinch fingertips
    ctx.fillStyle = tip ? '#ffb238' : '#ffffff';  // amber tips, white joints
    ctx.beginPath(); ctx.arc(x, y, tip ? 8 : i === 0 ? 8 : 5, 0, 7); ctx.fill();  // bigger dots for the tips and the wrist
  });

  if (pose === 'pinch') {  // the nova flare: the only moment that confirms
    const cx = (P[4][0] + P[8][0]) / 2, cy = (P[4][1] + P[8][1]) / 2;  // between thumb and index tips
    ctx.fillStyle = 'rgba(255,178,56,.35)'; ctx.beginPath(); ctx.arc(cx, cy, 24, 0, 7); ctx.fill();  // soft glow
    ctx.fillStyle = '#ffb238'; ctx.beginPath(); ctx.arc(cx, cy, 10, 0, 7); ctx.fill();  // bright centre
    ctx.strokeStyle = '#ffb238'; ctx.lineWidth = 3;  // the color and width of the rays
    for (let k = 0; k < 8; k++) {  // 8 short rays around it
      const a = (k * Math.PI) / 4;  // the direction of this ray
      // draw it from the inside to the outside
      ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * 32, cy + Math.sin(a) * 32); ctx.lineTo(cx + Math.cos(a) * 44, cy + Math.sin(a) * 44); ctx.stroke();
    }
  }
}
