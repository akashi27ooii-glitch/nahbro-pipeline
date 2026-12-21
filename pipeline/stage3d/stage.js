// Nah Bro Files 3D stage: blocky characters, sets and an automatic camera director.
// Loaded by pipeline/render3d.py in headless Chromium. Python sends a timeline with setup(),
// then calls renderAt(t) for every frame and screenshots the canvas. Overlays (captions,
// bubbles, phone cards, labels) are drawn by Python on top, so this file only does the world.
import * as THREE from 'three';

const Q = new URLSearchParams(location.search);
const W = +(Q.get('w') || 1080), H = +(Q.get('h') || 1920);
const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: Q.get('aa') !== '0', preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H, false);
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const cam = new THREE.PerspectiveCamera(45, W / H, 0.1, 400);
const hemi = new THREE.HemisphereLight('#dff3ff', '#6a5a4a', 0.9); scene.add(hemi);
const sun = new THREE.DirectionalLight('#fff1d6', 2.2); sun.castShadow = true;
sun.shadow.mapSize.set(+(Q.get('sm') || 2048), +(Q.get('sm') || 2048));
Object.assign(sun.shadow.camera, { left: -30, right: 30, top: 30, bottom: -30, near: 1, far: 140 });
sun.shadow.bias = -0.0005;
scene.add(sun); scene.add(sun.target);
const fill = new THREE.DirectionalLight('#ffffff', .55); scene.add(fill); scene.add(fill.target);
const rim = new THREE.DirectionalLight('#cfe4ff', 1.6); scene.add(rim); scene.add(rim.target); // back light: bright edge that lifts characters off the set // soft front light that follows the camera so faces read in every set

// ------------------------------------------------------------ helpers
const mats = new Map();
function M(c, emissive = 0) {
  const k = c + '|' + emissive;
  if (!mats.has(k)) mats.set(k, new THREE.MeshStandardMaterial({ color: c, roughness: .85, emissive: emissive ? c : '#000', emissiveIntensity: emissive }));
  return mats.get(k);
}
const BOX = new THREE.BoxGeometry(1, 1, 1);
function box(w, h, d, c, x = 0, y = 0, z = 0, parent = scene, opts = {}) {
  const m = new THREE.Mesh(BOX, Array.isArray(c) ? c : (c instanceof THREE.Material ? c : M(c, opts.glow || 0)));
  m.scale.set(w, h, d); m.position.set(x, y, z);
  m.castShadow = opts.cast !== false; m.receiveShadow = true;
  parent.add(m); return m;
}
let seed = 11;
const R = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const easeIO = t => (t = clamp(t), t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
const easeOut = t => 1 - Math.pow(1 - clamp(t), 3);
const easeBack = t => { t = clamp(t); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
function textTex(lines, o = {}) {
  const c = document.createElement('canvas'); c.width = o.w || 1024; c.height = o.h || 256;
  const x = c.getContext('2d');
  if (o.bg) { x.fillStyle = o.bg; x.fillRect(0, 0, c.width, c.height); }
  x.textAlign = 'center'; x.textBaseline = 'middle';
  x.font = `${o.weight || 900} ${o.size || 150}px ${o.font || 'Impact, Anton, sans-serif'}`;
  if (o.glow) { x.shadowColor = o.glow; x.shadowBlur = 40; }
  x.fillStyle = o.color || '#fff';
  lines.forEach((l, i) => x.fillText(l, c.width / 2, c.height / 2 + (i - (lines.length - 1) / 2) * (o.size || 150) * 1.05));
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
function sign(text, w, h, x, y, z, parent, o = {}) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: textTex(Array.isArray(text) ? text : [text], o), transparent: !o.bg, toneMapped: false }));
  m.position.set(x, y, z); if (o.ry) m.rotation.y = o.ry; parent.add(m); return m;
}
function cloud(parent, x, y, z) {
  const g = new THREE.Group(); const n = 3 + Math.floor(R() * 3);
  for (let k = 0; k < n; k++) box(4 + R() * 4, 1.5, 3 + R() * 2, '#ffffff', k * 2.6, R() * .7, R() * 2, g, { cast: false });
  g.position.set(x, y, z); parent.add(g);
}
function stars(parent, n = 900, r = 150) {
  const p = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { const a = R() * Math.PI * 2, b = R() * Math.PI * .5, rr = r * (.8 + R() * .2); p[i * 3] = Math.cos(a) * Math.cos(b) * rr; p[i * 3 + 1] = Math.sin(b) * rr + 5; p[i * 3 + 2] = -Math.abs(Math.sin(a) * Math.cos(b) * rr) - 20; }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3));
  parent.add(new THREE.Points(g, new THREE.PointsMaterial({ color: '#ffffff', size: 1.6, sizeAttenuation: false })));
}

// ------------------------------------------------------------ sets
// Characters stand around z=0, x in [-4, 4]; the camera looks from +z.
const SETS = {};
const setLooks = {};
function defSet(name, look, build) { SETS[name] = () => { const g = new THREE.Group(); g.visible = false; scene.add(g); seed = 11 + name.length * 97; build(g); return g; }; setLooks[name] = look; }

const DAY = { bg: '#8fd3ff', fog: ['#bfe6ff', 45, 140], hemi: ['#dff3ff', '#7a6a4a', .95], sun: ['#fff1d6', 2.3, [14, 30, 22]], exp: 1.05 };

defSet('studio', { bg: '#1b2440', fog: ['#1b2440', 30, 70], hemi: ['#b9c4ff', '#2a2040', .75], sun: ['#ffe2c2', 1.6, [8, 22, 18]], exp: 1.1, points: [['#f28c28', 40, [-7, 6, -4]], ['#9b8ac4', 40, [7, 6, -4]]] }, g => {
  box(60, 1, 40, '#232d52', 0, -.5, 0, g);
  for (let x = -24; x <= 24; x += 4) box(.08, 1.02, 40, '#2c3866', x, -.49, 0, g, { cast: false });
  box(60, 26, 1, '#1b2440', 0, 13, -9, g);
  for (let i = -5; i <= 5; i++) box(1.4, 26, .4, i % 2 ? '#222c50' : '#26315c', i * 5, 13, -8.4, g, { cast: false });
  sign(['NAH BRO', 'FILES'], 16, 8, 0, 12.5, -8.1, g, { color: '#ffb066', glow: '#f28c28', size: 200, h: 512 });
  box(30, .25, .25, '#f28c28', 0, 6.5, -8.1, g, { glow: 2.5, cast: false });
  box(30, .25, .25, '#9b8ac4', 0, 18.6, -8.1, g, { glow: 2.5, cast: false });
  for (const s of [-1, 1]) { box(.3, 14, .3, '#f28c28', s * 15, 7, -8.1, g, { glow: 2.5, cast: false }); }
  // couch + plants so it reads as a hangout set
  box(9, 1.3, 2.6, '#f28c28', 0, .65, -6.4, g); box(9, 2.4, .8, '#d9731a', 0, 1.9, -7.5, g);
  box(.9, 2, 2.6, '#d9731a', -4.7, 1, -6.4, g); box(.9, 2, 2.6, '#d9731a', 4.7, 1, -6.4, g);
  for (const s of [-1, 1]) { box(1.4, 1.6, 1.4, '#f5efe6', s * 9, .8, -6.5, g); box(2.2, 2.2, 2.2, '#3fae4f', s * 9, 2.8, -6.5, g); box(1.4, 1.4, 1.4, '#5acb5f', s * 9, 4.3, -6.5, g); }
});

defSet('room', { bg: '#f3d9b1', fog: ['#f3d9b1', 40, 80], hemi: ['#fff3e0', '#6b4a30', .9], sun: ['#ffe0b0', 1.9, [-10, 20, 16]], exp: 1.05, points: [['#ffcf8a', 30, [7, 6, -3]]] }, g => {
  box(40, 1, 30, '#b07a4a', 0, -.5, 0, g);
  for (let x = -20; x <= 20; x += 1.6) box(.06, 1.01, 30, '#9a683c', x, -.49, 0, g, { cast: false });
  box(40, 20, 1, '#f3d9b1', 0, 10, -8, g); box(1, 20, 30, '#ecccA0', -12, 10, 0, g);
  box(40, .8, .3, '#fff', 0, .4, -7.4, g);
  // window with sky
  box(7, 5, .3, '#ffffff', -5, 7.5, -7.4, g); box(6.2, 4.2, .3, '#9fdcff', -5, 7.5, -7.3, g, { glow: .6 });
  box(.25, 4.2, .4, '#ffffff', -5, 7.5, -7.2, g); box(6.2, .25, .4, '#ffffff', -5, 7.5, -7.2, g);
  // couch
  box(8, 1.4, 2.8, '#5a67d8', 1.5, .7, -5.6, g); box(8, 2.6, .9, '#4c56b8', 1.5, 2, -6.8, g);
  box(.9, 2.1, 2.8, '#4c56b8', -2.4, 1.05, -5.6, g); box(.9, 2.1, 2.8, '#4c56b8', 5.4, 1.05, -5.6, g);
  box(1.6, 1.2, .5, '#ffd166', 0, 2, -6.1, g); box(1.6, 1.2, .5, '#f25f5c', 3.2, 2, -6.1, g);
  // TV on a stand
  box(4.5, 1.4, 1.6, '#3a2a20', 9, .7, -6.4, g); box(5, 3, .3, '#111', 9, 3.4, -6.6, g); box(4.6, 2.6, .1, '#3b7bd6', 9, 3.4, -6.4, g, { glow: .8, cast: false });
  // lamp, rug, posters, plant, shelf
  box(.2, 5, .2, '#333', -9, 2.5, -6, g); box(1.6, 1.2, 1.6, '#ffe9a6', -9, 5.4, -6, g, { glow: 1.2 });
  box(10, .06, 6, '#e76f51', 0, .03, 0, g, { cast: false }); box(9, .07, 5, '#f4a261', 0, .04, 0, g, { cast: false });
  box(2.4, 3.2, .1, '#2a9d8f', 3, 8, -7.4, g, { cast: false }); box(2.4, 3.2, .1, '#e9c46a', 6, 8.4, -7.4, g, { cast: false });
  box(1.2, 1.4, 1.2, '#c2703d', -11, .7, -6, g); box(2, 2.4, 2, '#3fae4f', -11, 2.6, -6, g);
  box(.3, 8, 4, '#8a5a32', -11.4, 6, 3, g);
});

defSet('restaurant', { bg: '#2a1a14', fog: ['#2a1a14', 30, 70], hemi: ['#ffd9a8', '#3a2010', .55], sun: ['#ffcf99', 1.3, [6, 22, 14]], exp: 1.2, points: [['#ffb347', 35, [-4, 7, -2]], ['#ffb347', 35, [5, 7, -2]]] }, g => {
  for (let x = -14; x < 14; x += 2) for (let z = -8; z < 10; z += 2) box(2, .2, 2, ((x + z) / 2) % 2 ? '#e8e0d0' : '#2b2b2b', x + 1, -.1, z + 1, g, { cast: false });
  const brick = new THREE.CanvasTexture((() => { const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d'); x.fillStyle = '#8c3b2e'; x.fillRect(0, 0, 256, 256); x.strokeStyle = '#5e241b'; x.lineWidth = 6; for (let r = 0; r < 8; r++) { x.beginPath(); x.moveTo(0, r * 32); x.lineTo(256, r * 32); x.stroke(); for (let k = 0; k < 4; k++) { const bx = k * 64 + (r % 2) * 32; x.beginPath(); x.moveTo(bx, r * 32); x.lineTo(bx, r * 32 + 32); x.stroke(); } } return c; })());
  brick.wrapS = brick.wrapT = THREE.RepeatWrapping; brick.repeat.set(8, 4); brick.colorSpace = THREE.SRGBColorSpace;
  box(40, 20, 1, new THREE.MeshStandardMaterial({ map: brick, roughness: .9 }), 0, 10, -8, g);
  sign('Bella Notte', 10, 2.5, 0, 12, -7.4, g, { color: '#ffd59a', glow: '#ff9a3c', size: 170, font: 'Georgia, serif', weight: 700 });
  // night window
  box(8, 5, .3, '#3a2418', 9, 6.5, -7.4, g); box(7.2, 4.2, .3, '#1b2a55', 9, 6.5, -7.3, g, { glow: .5 });
  for (let i = 0; i < 9; i++) box(.5, .5, .1, '#ffe08a', 6 + R() * 6, 5 + R() * 3, -7.1, g, { glow: 1.5, cast: false });
  function table(x, z) {
    box(3, .2, 3, '#ffffff', x, 3.1, z, g); box(3.1, 1.2, 3.1, '#f5efe6', x, 2.5, z, g, { cast: false }); box(.3, 3, .3, '#3a2418', x, 1.5, z, g);
    box(.25, .5, .25, '#fff5d0', x, 3.45, z, g, { glow: 2 }); box(.1, .15, .1, '#ffb347', x, 3.78, z, g, { glow: 4, cast: false });
    for (const s of [-1, 1]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(.5, .45, .08, 20), M('#ffffff')); p.position.set(x + s * .7, 3.25, z); g.add(p); }
  }
  table(-7, -4); table(7, -4); table(-10, 3);
  for (const x of [-12, -3, 3, 12]) { box(4, 1.2, 1.5, '#7a1f2b', x, .6, -6.8, g); box(4, 3, .6, '#661a24', x, 2, -7.4, g); }
  for (const x of [-7, 0, 7]) { box(.05, 4, .05, '#111', x, 15, -2, g, { cast: false }); box(1.4, .8, 1.4, '#ffcc66', x, 12.8, -2, g, { glow: 2.5, cast: false }); }
});

// Family dining room on a winter evening: long table with dinner, fireplace with stockings, a decorated
// tree and string lights that twinkle (bulbs registered in TWINKLE, animated in renderAt). For family
// dinners, holidays, meeting-the-parents and confession stories (our best category, Dec 21 review).
const TWINKLE = [];
function bulb(c, x, y, z, g, s = .32) {
  const m = new THREE.MeshStandardMaterial({ color: c, emissive: c, emissiveIntensity: 2.2, roughness: .5 });
  const b = box(s, s, s, m, x, y, z, g, { cast: false }); TWINKLE.push({ m, ph: R() * 6.28, sp: 2 + R() * 3 }); return b;
}
defSet('dining', { bg: '#2b1a14', fog: ['#2b1a14', 34, 75], hemi: ['#ffe2bf', '#3a2016', .75], sun: ['#ffd6a0', 1.5, [-8, 22, 16]], exp: 1.15, points: [['#ff9a4a', 38, [-9, 4, -5]], ['#ffd27a', 30, [0, 9, -3]], ['#9fd0ff', 14, [9, 6, -6]]] }, g => {
  // floor boards, wallpaper with stripes, wainscot
  box(44, 1, 30, '#7a4a2a', 0, -.5, 0, g);
  for (let x = -22; x <= 22; x += 1.6) box(.06, 1.01, 30, '#653b20', x, -.49, 0, g, { cast: false });
  box(44, 20, 1, '#7d2f35', 0, 10, -9, g);
  for (let x = -21; x <= 21; x += 2.4) box(.5, 20, .1, '#8f3a40', x, 10, -8.45, g, { cast: false });
  box(44, 3.2, .3, '#4a2a1a', 0, 1.6, -8.35, g); box(44, .3, .5, '#c9a36a', 0, 3.3, -8.3, g);
  box(1, 20, 30, '#6e2a30', -15, 10, 0, g); box(1, 20, 30, '#6e2a30', 15, 10, 0, g);
  // night window with falling-snow dots
  box(7, 6, .3, '#f1e4cc', 3.5, 9.4, -8.3, g); box(6.2, 5.2, .3, '#1c2c55', 3.5, 9.4, -8.2, g, { glow: .45 });
  box(.25, 5.2, .4, '#f1e4cc', 3.5, 9.4, -8.05, g); box(6.2, .25, .4, '#f1e4cc', 3.5, 9.4, -8.05, g);
  for (let i = 0; i < 14; i++) box(.18, .18, .05, '#ffffff', 0.7 + R() * 5.6, 7.1 + R() * 4.6, -8, g, { glow: 1.2, cast: false });
  box(7.6, .4, 1, '#f1e4cc', 3.5, 6.2, -7.9, g);
  // fireplace with fire, mantel, stockings
  const fx = 9.5;
  box(7, 6, 1.6, '#b9a48a', fx, 3, -7.9, g); box(4, 3.4, .4, '#1a0f0a', fx, 1.9, -7.05, g, { cast: false });
  box(7.8, .5, 2, '#5a3a22', fx, 6.2, -7.8, g);
  for (let k = 0; k < 4; k++) box(.6 + R() * .5, .9 + R() * .9, .3, k % 2 ? '#ff8a2a' : '#ffd04a', fx - 1.2 + k * .8, 1.1, -6.9, g, { glow: 3, cast: false });
  ['#d62828', '#2a9d4f', '#f1faee'].forEach((c, k) => { box(.9, 1.6, .4, c, fx - 2 + k * 2, 5.2, -6.8, g); box(1.3, .5, .4, '#f1faee', fx - 2 + k * 2, 6, -6.8, g); });
  box(3, 2.2, .2, '#d9b36a', fx, 9, -8.3, g); box(2.6, 1.8, .1, '#3d5a80', fx, 9, -8.2, g, { cast: false });
  // dinner table (behind the actors, shifted right so the tree fits on the left of a portrait frame)
  const T = 3;
  box(10, .5, 3.6, '#5a3520', T, 3, -4.6, g); box(10.2, .9, 3.8, '#f3ead8', T, 2.95, -4.6, g, { cast: false });
  for (const x of [T - 4.4, T + 4.4]) for (const z of [-6, -3.2]) box(.4, 2.8, .4, '#4a2a18', x, 1.4, z, g);
  box(2.2, 1.1, 1.6, '#c8752e', T, 3.85, -4.6, g); box(1.6, .5, 1.2, '#d98a3d', T, 4.55, -4.6, g);
  box(3, .1, 2.2, '#e9e3d6', T, 3.3, -4.6, g, { cast: false });
  for (const x of [T - 3.8, T - 2.3, T + 2.3, T + 3.8]) { const p = new THREE.Mesh(new THREE.CylinderGeometry(.6, .55, .08, 20), M('#ffffff')); p.position.set(x, 3.42, -4.6); g.add(p); box(.5, .3, .5, x < T ? '#7fb069' : '#e07a5f', x, 3.6, -4.6, g, { cast: false }); }
  for (const x of [T - 1.6, T + 1.6]) { box(.3, 1.1, .3, '#fff5d6', x, 4, -4.6, g); box(.12, .22, .12, '#ffb347', x, 4.7, -4.6, g, { glow: 4, cast: false }); }
  for (const x of [T - 3.3, T, T + 3.3]) { box(1.6, .3, 1.4, '#6b3d22', x, 2.1, -7.1, g); box(1.6, 3.4, .3, '#6b3d22', x, 3.6, -7.8, g); }
  // tree with star and twinkling bulbs (left of centre so it shows in portrait shots)
  const tx = -5.2, tz = -6.6, ts = .68;
  box(.8, 1.2, .8, '#5a3a22', tx, .6, tz, g);
  const tiers = [[5.2, 2.2], [4.2, 4], [3.1, 5.8], [2, 7.4], [1, 8.7]].map(([w, y]) => [w * ts, y * .95]);
  tiers.forEach(([w, y]) => box(w, 1.8, w, '#1f7a3a', tx, y, tz, g));
  box(.8, .8, .3, '#ffd84a', tx, 9.3, tz, g, { glow: 3.5, cast: false });
  const BC = ['#ff4d4d', '#ffd84a', '#4dc3ff', '#7dff7a', '#ff9af0'];
  tiers.slice(0, 4).forEach(([w, y], r) => { for (let k = 0; k < 4 + (3 - r); k++) bulb(BC[(k + r) % 5], tx - w / 2 + .2 + R() * (w - .4), y - .6 + R() * 1.2, tz + w / 2 + .05, g, .26); });
  [['#e63946', 1.2], ['#457b9d', .9], ['#2a9d4f', 1.1]].forEach(([c, s], k) => { box(s, s, s, c, tx - 1.4 + k * 1.4, s / 2, tz + 2.2, g); box(s + .05, s * .2, .2, '#ffd84a', tx - 1.4 + k * 1.4, s / 2, tz + 2.2 + s / 2, g, { cast: false }); });
  // string lights along the top of the back wall
  for (let x = -14; x <= 14; x += 1.1) bulb(BC[Math.abs(Math.round(x / 1.1)) % 5], x, 14 - Math.abs(Math.sin(x * .7)) * .9, -8.2, g, .34);
  // rug
  box(14, .06, 7, '#8d1f2a', 0, .03, 1, g, { cast: false }); box(13, .07, 6, '#b8862f', 0, .04, 1, g, { cast: false }); box(12, .08, 5, '#8d1f2a', 0, .05, 1, g, { cast: false });
});

function street(g, night) {
  box(240, 1, 240, night ? '#24452a' : '#6fbf5a', 0, -.5, 0, g);
  box(9, 1.02, 240, '#3c3f46', 0, -.49, -10, g);
  box(240, 1.02, 9, '#3c3f46', 0, -.49, 6, g); // cross street in front
  for (let z = -110; z < 120; z += 6) box(.35, 1.04, 2.6, '#f4f1e6', 0, -.48, z, g, { cast: false });
  box(3, 1.2, 240, '#c9c4b8', -6, -.4, -10, g); box(3, 1.2, 240, '#c9c4b8', 6, -.4, -10, g);
  const cols = ['#ff7aa8', '#ffd166', '#6ec6ff', '#9b8ac4', '#ff9f5a', '#7ee0b0', '#f25f5c'];
  function house(x, z, ry) {
    const h0 = new THREE.Group(); const c = cols[Math.floor(R() * cols.length)]; const w = 7 + R() * 3, h = 5 + R() * 5, d = 7;
    box(w, h, d, c, 0, h / 2, 0, h0); box(w + .8, .8, d + .8, '#5b4a3c', 0, h + .4, 0, h0); box(w - 1, 1.4, d - 1, '#e9e2d0', 0, h + 1.5, 0, h0);
    box(1.6, 2.8, .3, '#7a4a2a', 0, 1.4, d / 2 + .1, h0);
    for (const wx of [-w / 3, w / 3]) { box(1.6, 1.6, .3, night ? '#ffd36b' : '#cdeeff', wx, h - 1.8, d / 2 + .1, h0, { glow: night ? 1.6 : .2 }); box(1.9, .25, .4, '#fff', wx, h - .9, d / 2 + .15, h0); }
    h0.position.set(x, 0, z); h0.rotation.y = ry; g.add(h0);
  }
  // row of houses facing the camera behind the cross street, and down both sides of the long street
  for (let x = -40; x <= 40; x += 11) if (Math.abs(x) > 6) house(x, -9, 0);
  for (let z = -100; z < -12; z += 11) { house(-14, z, Math.PI / 2); house(14, z, -Math.PI / 2); }
  for (let x = -38; x < 40; x += 13) if (Math.abs(x) > 8) { box(.8, 5, .8, '#8a5a32', x, 2.5, -3.5, g); box(4, 1.2, 4, '#3fae4f', x, 5.4, -3.5, g); box(2.6, 1, 2.6, '#5acb5f', x, 6.4, -3.5, g); }
  for (let x = -30; x <= 30; x += 15) { box(.3, 7, .3, '#333', x + 4, 3.5, -2.2, g); box(1.4, .4, .7, '#ffeeaa', x + 4, 7, -2.2, g, { glow: night ? 3 : .3 }); }
  const car = new THREE.Group(); box(4.2, 1.3, 2.2, '#e63946', 0, 1.05, 0, car); box(2.4, 1, 2, '#c92f3b', -.2, 2.1, 0, car); box(2.2, .8, 2.05, '#bfe7ff', -.2, 2.1, 0, car);
  for (const [x, z] of [[-1.3, 1.1], [1.3, 1.1], [-1.3, -1.1], [1.3, -1.1]]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(.55, .55, .4, 16), M('#111')); w.rotation.x = Math.PI / 2; w.position.set(x, .55, z); car.add(w); }
  car.position.set(-9, 0, 4.5); g.add(car);
  if (night) { stars(g); const moon = new THREE.Mesh(new THREE.SphereGeometry(4, 24, 16), new THREE.MeshBasicMaterial({ color: '#fff6d5' })); moon.position.set(-30, 45, -110); g.add(moon); }
  else for (let i = 0; i < 12; i++) cloud(g, -70 + R() * 140, 30 + R() * 12, -110 + R() * 50);
}
defSet('street', DAY, g => street(g, false));
defSet('street_night', { bg: '#0d1430', fog: ['#0d1430', 40, 120], hemi: ['#8090ff', '#202030', .8], sun: ['#9fb0ff', 1.1, [-14, 30, 18]], exp: 1.2, points: [['#ffd38a', 40, [4, 6.5, -1]], ['#ffd38a', 30, [-11, 6.5, -1]]] }, g => street(g, true));

defSet('office', { bg: '#dfe7ef', fog: ['#dfe7ef', 40, 90], hemi: ['#ffffff', '#5a6070', 1.0], sun: ['#ffffff', 1.6, [10, 24, 18]], exp: 1.0 }, g => {
  box(40, 1, 30, '#7d8aa3', 0, -.5, 0, g);
  box(40, 20, 1, '#eef1f5', 0, 10, -9, g);
  for (let i = -3; i <= 3; i++) { box(4.6, 7, .3, '#9ccaf0', i * 5.4, 7.5, -8.4, g, { glow: .5 }); box(.4, 7.4, .5, '#ffffff', i * 5.4 + 2.5, 7.5, -8.3, g); }
  for (let i = 0; i < 14; i++) { const h = 3 + R() * 5; box(2 + R() * 2, h, .2, '#6f8db3', -18 + i * 2.8, 4 + h / 2, -8.55, g, { cast: false }); }
  box(40, .2, 30, '#f5f7fa', 0, 16, 0, g, { cast: false });
  for (let x = -12; x <= 12; x += 8) box(4, .1, 1.5, '#ffffff', x, 15.85, -2, g, { glow: 1.5, cast: false });
  function desk(x, z) {
    box(5, .25, 2.4, '#f2f2f2', x, 3, z, g); for (const s of [-1, 1]) box(.25, 3, 2.2, '#c9ced6', x + s * 2.3, 1.5, z, g);
    box(2, 1.4, .15, '#111', x, 4, z - .6, g); box(1.8, 1.2, .1, '#3b82f6', x, 4, z - .5, g, { glow: .9, cast: false }); box(.2, .6, .2, '#111', x, 3.3, z - .6, g);
    box(1.4, .15, .5, '#333', x, 3.2, z + .3, g, { cast: false });
    box(1.6, .3, 1.6, '#2b2b2b', x, 1.9, z + 2, g); box(1.6, 1.8, .3, '#2b2b2b', x, 2.9, z + 2.8, g); box(.2, 1.9, .2, '#555', x, 1, z + 2, g);
  }
  desk(-9, -5); desk(9, -5); desk(-12, 2);
  box(1.4, 1.6, 1.4, '#c2703d', 12, .8, -1, g); box(2.4, 3, 2.4, '#3fae4f', 12, 3.2, -1, g);
  box(1.2, 3.4, 1.2, '#dfe7f0', -4, 1.7, -7.5, g); box(1, 1.4, 1, '#8fd3ff', -4, 4.1, -7.5, g, { glow: .3 });
  sign('Q4 TARGETS', 6, 1.5, 6, 12.5, -8.2, g, { color: '#1b2440', size: 140, bg: '#ffffff' });
});

defSet('school', { bg: '#f0f0e6', fog: ['#f0f0e6', 40, 90], hemi: ['#ffffff', '#606050', 1.0], sun: ['#fff6e0', 1.6, [8, 24, 18]], exp: 1.0 }, g => {
  for (let x = -20; x < 20; x += 2) for (let z = -8; z < 12; z += 2) box(2, .2, 2, ((x + z) / 2) % 2 ? '#e9e4d4' : '#cfc8b2', x + 1, -.1, z + 1, g, { cast: false });
  box(44, 20, 1, '#f6f1dc', 0, 10, -8, g); box(44, 2, .4, '#2a9d8f', 0, 1, -7.6, g, { cast: false });
  const lockerCols = ['#3d5a80', '#2a9d8f'];
  for (let i = -10; i <= 10; i++) {
    const c = lockerCols[(i + 20) % 2 ? 0 : 0]; const x = i * 1.6;
    box(1.5, 6.5, 1.2, c, x, 3.25, -7.1, g); box(.08, 6.3, .05, '#2a3d5a', x + .76, 3.25, -6.48, g, { cast: false });
    for (let v = 0; v < 3; v++) box(.9, .08, .05, '#2a3d5a', x, 5.8 - v * .25, -6.48, g, { cast: false });
    box(.12, .5, .12, '#c0c0c0', x + .5, 3.4, -6.45, g, { cast: false });
  }
  sign('GO TIGERS!', 10, 2.4, 0, 10.5, -7.4, g, { color: '#ffffff', bg: '#f28c28', size: 150 });
  const clk = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, .2, 32), M('#ffffff')); clk.rotation.x = Math.PI / 2; clk.position.set(9, 13, -7.4); g.add(clk);
  box(.1, .7, .1, '#111', 9, 13.3, -7.25, g, { cast: false }); box(.5, .1, .1, '#111', 9.25, 13, -7.25, g, { cast: false });
  box(5, 3, .2, '#2f4f3a', -11, 9, -7.4, g); sign(['2 + 2 = 4'], 4, 1.4, -11, 9, -7.25, g, { color: '#ffffff', size: 120, font: 'Comic Sans MS, sans-serif' });
  box(1.6, 4, 1.2, '#c0392b', 14, 2, -6.5, g); sign('EXIT', 2.4, .8, 14, 7.5, -7.4, g, { color: '#ff3b30', bg: '#ffffff', size: 160 });
});

defSet('space', { bg: '#04040c', fog: null, hemi: ['#8899ff', '#101020', .35], sun: ['#ffffff', 2.8, [20, 18, 10]], exp: 1.1 }, g => {
  stars(g, 2200, 160);
  const ground = new THREE.Mesh(new THREE.CylinderGeometry(120, 120, 1, 64), M('#8a8a96')); ground.position.y = -.5; ground.receiveShadow = true; g.add(ground);
  for (let i = 0; i < 40; i++) { const r = .8 + R() * 3; const c = new THREE.Mesh(new THREE.CylinderGeometry(r, r * .8, .2, 20), M('#6c6c78')); c.position.set(-40 + R() * 80, .02, -40 + R() * 36); c.receiveShadow = true; g.add(c); }
  for (let i = 0; i < 18; i++) box(1 + R() * 2, .6 + R() * 1.5, 1 + R() * 2, '#74747f', -40 + R() * 80, .3, -30 + R() * 26, g);
  const planet = new THREE.Mesh(new THREE.IcosahedronGeometry(16, 2), new THREE.MeshStandardMaterial({ color: '#3b82f6', flatShading: true, roughness: 1 })); planet.position.set(-26, 38, -110); g.add(planet);
  const p2 = new THREE.Mesh(new THREE.IcosahedronGeometry(7, 1), new THREE.MeshStandardMaterial({ color: '#f28c28', flatShading: true })); p2.position.set(32, 26, -90); g.add(p2);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(11, .8, 6, 40), new THREE.MeshStandardMaterial({ color: '#ffd59a', flatShading: true })); ring.position.copy(p2.position); ring.rotation.x = 1.2; g.add(ring);
  const flag = new THREE.Group(); box(.15, 5, .15, '#ddd', 0, 2.5, 0, flag); box(2.4, 1.5, .05, '#e63946', 1.2, 4.2, 0, flag); flag.position.set(7, 0, -4); g.add(flag);
});

defSet('desert', { bg: '#ffc07a', fog: ['#ffd29a', 50, 170], hemi: ['#fff1d6', '#a0703a', 1.0], sun: ['#fff0c8', 2.6, [16, 26, 14]], exp: 1.0 }, g => {
  box(260, 1, 260, '#e9c27a', 0, -.5, 0, g);
  for (let i = 0; i < 16; i++) { const d = new THREE.Mesh(new THREE.SphereGeometry(10 + R() * 12, 16, 8), M('#e2b56a')); d.scale.y = .18; d.position.set(-80 + R() * 160, 0, -30 - R() * 80); d.receiveShadow = true; g.add(d); }
  for (const [x, z, h] of [[-40, -90, 22], [-18, -110, 30], [30, -100, 26], [55, -80, 18]]) { box(18, h, 14, '#c0603a', x, h / 2, z, g); box(14, 4, 10, '#a84f2e', x, h + 2, z, g); }
  function cactus(x, z, s = 1) { box(.9 * s, 5 * s, .9 * s, '#3f9e4a', x, 2.5 * s, z, g); box(.7 * s, 2 * s, .7 * s, '#3f9e4a', x - 1 * s, 3 * s, z, g); box(1 * s, .7 * s, .7 * s, '#3f9e4a', x - .6 * s, 2.2 * s, z, g); box(.7 * s, 1.6 * s, .7 * s, '#3f9e4a', x + 1 * s, 3.6 * s, z, g); box(1 * s, .7 * s, .7 * s, '#3f9e4a', x + .6 * s, 3 * s, z, g); }
  cactus(-8, -5); cactus(9, -7, 1.3); cactus(-20, -18, 1.5); cactus(22, -24, 1.6);
  const s = new THREE.Mesh(new THREE.SphereGeometry(9, 24, 16), new THREE.MeshBasicMaterial({ color: '#fff3b0' })); s.position.set(20, 40, -150); g.add(s);
  for (let i = 0; i < 4; i++) cloud(g, -60 + R() * 120, 34 + R() * 8, -120 + R() * 30);
  box(3, 3, 3, '#d9a75a', 6, 1.2, -2, g); // a rock
});


defSet('sky', { bg: '#9fd2ff', fog: ['#cfe8ff', 30, 120], hemi: ['#ffffff', '#b9d6ff', 1.15], sun: ['#fff6e6', 2.0, [12, 30, 20]], exp: 1.08 }, g => {
  // a world above the clouds: soft cloud floor, floating islands, a distant tower
  for (let x = -60; x <= 60; x += 5) for (let z = -70; z <= 20; z += 5) box(5.2 + R() * 2, 1.2 + R() * 1.2, 5.2 + R() * 2, R() < .5 ? '#ffffff' : '#f2f7ff', x + R() * 2, -.8 + R() * .5, z + R() * 2, g, { cast: false });
  for (let i = 0; i < 14; i++) cloud(g, -60 + R() * 120, 6 + R() * 22, -90 + R() * 60);
  function island(x, y, z, s) {
    box(6 * s, 1.2 * s, 6 * s, '#6fbf5a', x, y, z, g); box(5 * s, 2 * s, 5 * s, '#8a6a4a', x, y - 1.5 * s, z, g); box(3 * s, 2 * s, 3 * s, '#7a5a3a', x, y - 3.3 * s, z, g);
    box(.5 * s, 2.5 * s, .5 * s, '#8a5a32', x + 1 * s, y + 1.8 * s, z, g); box(2.4 * s, 1.6 * s, 2.4 * s, '#3fae4f', x + 1 * s, y + 3.6 * s, z, g);
  }
  island(-16, 9, -30, 1.4); island(18, 14, -40, 1.1); island(-6, 18, -60, 1.6); island(26, 5, -18, .8);
  const tower = new THREE.Group(); box(5, 26, 5, '#f0e6d2', 0, 13, 0, tower); box(6, 2, 6, '#c9b896', 0, 26.5, 0, tower); box(5.4, 4, 5.4, '#ffffff', 0, 29, 0, tower); box(4, 3, 4, '#3a9e8a', 0, 32.5, 0, tower);
  for (let y = 5; y < 24; y += 4) box(1.4, 2, .3, '#7aa7d9', 0, y, 2.6, tower, { glow: .3 });
  tower.position.set(10, -4, -55); g.add(tower);
  // stepping-stone clouds the characters stand on
  box(14, 1, 8, '#ffffff', 0, -.5, 0, g);
});

defSet('school_ext', DAY, g => {
  box(240, 1, 240, '#6fbf5a', 0, -.5, 0, g);
  for (let x = -24; x < 24; x += 2) for (let z = -8; z < 14; z += 2) box(2, .2, 2, ((x + z) / 2) % 2 ? '#c9c4b8' : '#b8b2a5', x + 1, -.1, z + 1, g, { cast: false });
  const brick = new THREE.CanvasTexture((() => { const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d'); x.fillStyle = '#a5483a'; x.fillRect(0, 0, 256, 256); x.strokeStyle = '#6e2b22'; x.lineWidth = 5; for (let r = 0; r < 8; r++) { x.beginPath(); x.moveTo(0, r * 32); x.lineTo(256, r * 32); x.stroke(); for (let k = 0; k < 4; k++) { const bx = k * 64 + (r % 2) * 32; x.beginPath(); x.moveTo(bx, r * 32); x.lineTo(bx, r * 32 + 32); x.stroke(); } } return c; })());
  brick.wrapS = brick.wrapT = THREE.RepeatWrapping; brick.repeat.set(10, 5); brick.colorSpace = THREE.SRGBColorSpace;
  const bm = new THREE.MeshStandardMaterial({ map: brick, roughness: .9 });
  box(56, 18, 10, bm, 0, 9, -16, g); box(58, 1.2, 11, '#e9e2d0', 0, 18.6, -16, g);
  for (let fl = 0; fl < 2; fl++) for (let x = -24; x <= 24; x += 6) if (Math.abs(x) > 4) { box(3.4, 3.6, .3, '#ffffff', x, 5 + fl * 7, -10.9, g); box(3, 3.2, .3, '#a9dcff', x, 5 + fl * 7, -10.8, g, { glow: .25 }); }
  box(7, 7, .4, '#ffffff', 0, 3.5, -10.8, g); box(6, 6.4, .4, '#3b2a20', 0, 3.2, -10.7, g);
  sign('TOWN HIGH', 16, 3, 0, 14.6, -10.6, g, { color: '#ffffff', bg: '#1d4e89', size: 180 });
  for (let k = 0; k < 4; k++) box(12 - k * 1.2, .5, 1.4, '#d8d2c4', 0, .25 + k * .5, -9.6 + k * .6 * -1, g);
  // flagpole, trees, bike rack, bench, food truck
  box(.25, 14, .25, '#dddddd', -16, 7, -8, g); box(3, 1.8, .05, '#e63946', -14.5, 13, -8, g);
  for (const x of [-22, 22, -30, 30]) { box(.9, 5, .9, '#8a5a32', x, 2.5, -6, g); box(4.4, 3, 4.4, '#3fae4f', x, 6, -6, g); box(3, 1.6, 3, '#5acb5f', x, 8.1, -6, g); }
  box(5, .3, 1.4, '#7a4a2a', 9, 1.4, -6, g); for (const s of [-2, 2]) box(.3, 1.4, 1.2, '#444', 9 + s, .7, -6, g);
  const truck = new THREE.Group(); box(8, 4.4, 3.6, '#ffd166', 0, 2.6, 0, truck); box(3, 3, 3.5, '#f4a261', 5, 2, 0, truck); box(4.5, 1.6, .2, '#2b2b2b', -.5, 3.4, 1.85, truck); sign('TACOS', 4, 1, -.5, 5.4, 1.9, truck, { color: '#e63946', size: 160 });
  for (const [x, z] of [[-2.5, 1.9], [3.5, 1.9], [-2.5, -1.9], [3.5, -1.9]]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(.7, .7, .5, 16), M('#111')); w.rotation.x = Math.PI / 2; w.position.set(x, .7, z); truck.add(w); }
  truck.position.set(-20, 0, 2); truck.rotation.y = .4; g.add(truck);
  for (let i = 0; i < 10; i++) cloud(g, -70 + R() * 140, 32 + R() * 10, -120 + R() * 40);
});

const builtSets = {};
const pointPool = [];
for (let i = 0; i < 3; i++) { const p = new THREE.PointLight('#fff', 0, 30, 1.6); scene.add(p); pointPool.push(p); }
let activeSet = null;
function useSet(name) {
  if (!SETS[name]) name = 'studio';
  if (activeSet === name) return;
  if (activeSet) builtSets[activeSet].visible = false;
  if (!builtSets[name]) builtSets[name] = SETS[name]();
  builtSets[name].visible = true; activeSet = name;
  const L = setLooks[name];
  scene.background = new THREE.Color(L.bg);
  scene.fog = L.fog ? new THREE.Fog(L.fog[0], L.fog[1], L.fog[2]) : null;
  hemi.color.set(L.hemi[0]); hemi.groundColor.set(L.hemi[1]); hemi.intensity = L.hemi[2];
  sun.color.set(L.sun[0]); sun.intensity = L.sun[1]; sun.position.set(...L.sun[2]); sun.target.position.set(0, 0, 0);
  renderer.toneMappingExposure = L.exp;
  pointPool.forEach((p, i) => { const d = (L.points || [])[i]; p.intensity = d ? d[1] : 0; if (d) { p.color.set(d[0]); p.position.set(...d[2]); } });
}

// ------------------------------------------------------------ characters
function faceTex(o, expr) {
  const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d');
  x.fillStyle = o.skin; x.fillRect(0, 0, 256, 256);
  if (o.mask) { x.fillStyle = '#2b2b33'; x.beginPath(); x.ellipse(128, 118, 128, 50, 0, 0, 7); x.fill(); x.fillStyle = '#e9e6ef'; x.beginPath(); x.ellipse(128, 200, 70, 56, 0, 0, 7); x.fill(); }
  if (o.blush) { x.fillStyle = 'rgba(255,120,120,.35)'; x.beginPath(); x.ellipse(52, 168, 26, 14, 0, 0, 7); x.ellipse(204, 168, 26, 14, 0, 0, 7); x.fill(); }
  x.strokeStyle = '#111'; x.lineWidth = 6; x.lineCap = 'round';
  const closed = expr.endsWith('_blink'); const e = expr.replace('_blink', '');
  const eye = (cx, cy, r, py = 0) => {
    if (closed) { x.lineWidth = 7; x.beginPath(); x.moveTo(cx - r, cy); x.quadraticCurveTo(cx, cy + r * .5, cx + r, cy); x.stroke(); return; }
    x.fillStyle = '#fff'; x.beginPath(); x.ellipse(cx, cy, r, r * 1.15, 0, 0, 7); x.fill(); x.lineWidth = 6; x.stroke();
    x.fillStyle = '#111'; x.beginPath(); x.arc(cx, cy + py, r * .5, 0, 7); x.fill();
    x.fillStyle = '#fff'; x.beginPath(); x.arc(cx + r * .2, cy + py - r * .25, r * .17, 0, 7); x.fill();
    if (o.lashes) { x.lineWidth = 5; x.beginPath(); x.moveTo(cx + r * .7, cy - r * .9); x.lineTo(cx + r * 1.2, cy - r * 1.3); x.moveTo(cx - r * .7, cy - r * .9); x.lineTo(cx - r * 1.2, cy - r * 1.3); x.stroke(); }
  };
  const brow = (a, b, c2, d) => { x.lineWidth = 10; x.strokeStyle = o.browC || '#111'; x.beginPath(); x.moveTo(...a); x.lineTo(...b); x.moveTo(...c2); x.lineTo(...d); x.stroke(); x.strokeStyle = '#111'; };
  if (e === 'shocked') {
    eye(82, 115, 32); eye(174, 115, 32); brow([50, 62], [108, 50], [148, 50], [206, 62]);
    x.fillStyle = '#5a1a1a'; x.beginPath(); x.ellipse(128, 200, 24, 30, 0, 0, 7); x.fill(); x.fillStyle = '#e05a6a'; x.beginPath(); x.ellipse(128, 215, 14, 10, 0, 0, 7); x.fill();
  } else if (e === 'angry') {
    eye(82, 122, 24, 4); eye(174, 122, 24, 4); brow([50, 78], [112, 100], [144, 100], [206, 78]);
    x.lineWidth = 8; x.beginPath(); x.moveTo(92, 210); x.quadraticCurveTo(128, 188, 164, 210); x.stroke();
  } else if (e === 'smug') {
    x.lineWidth = 8; x.beginPath(); x.moveTo(56, 120); x.lineTo(108, 114); x.moveTo(148, 114); x.lineTo(200, 120); x.stroke();
    if (!closed) { x.fillStyle = '#111'; x.beginPath(); x.arc(92, 124, 9, 0, 7); x.arc(176, 124, 9, 0, 7); x.fill(); }
    brow([56, 84], [108, 76], [148, 66], [200, 78]);
    x.lineWidth = 8; x.beginPath(); x.moveTo(92, 192); x.quadraticCurveTo(150, 210, 178, 176); x.stroke();
  } else if (e === 'talk') {
    eye(82, 118, 25); eye(174, 118, 25); brow([56, 74], [106, 70], [150, 70], [200, 74]);
    x.fillStyle = '#5a1a1a'; x.beginPath(); x.moveTo(96, 180); x.quadraticCurveTo(128, 240, 160, 180); x.closePath(); x.fill();
  } else {
    eye(82, 118, 25); eye(174, 118, 25); brow([56, 74], [106, 70], [150, 70], [200, 74]);
    x.lineWidth = 7; x.beginPath(); x.arc(128, 168, 32, .2 * Math.PI, .8 * Math.PI); x.stroke();
  }
  if (o.nose) { x.fillStyle = '#111'; x.beginPath(); x.ellipse(128, 168, 16, 11, 0, 0, 7); x.fill(); }
  if (o.glasses) { x.lineWidth = 7; x.strokeStyle = '#3a2a5a'; x.beginPath(); x.arc(82, 118, 40, 0, 7); x.moveTo(214, 118); x.arc(174, 118, 40, 0, 7); x.moveTo(122, 112); x.lineTo(134, 112); x.stroke(); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

const CAST = {
  kayla: { skin: '#c68a63', shirt: '#2a9d8f', pants: '#264653', shoes: '#ffffff', hair: 'bun', hairC: '#3b2418', lashes: true, earrings: true },
  marcus: { skin: '#8d5a3b', shirt: '#3d5a80', pants: '#22252b', shoes: '#f2f2f2', hair: 'short', hairC: '#1a1a1a', chain: true, phone: true },
  tash: { skin: '#f1c6a8', shirt: '#9b8ac4', pants: '#3a3f8f', shoes: '#f4a6c0', hair: 'long', hairC: '#f4a6c0', lashes: true, glasses: true, blush: true },
  kai: { skin: '#f3d3b8', shirt: '#1e1e24', pants: '#3b5b92', shoes: '#ffffff', hair: 'spiky', hairC: '#e9ecf2', hood: true, hoodC: '#2a2a33' },
  mia: { skin: '#f6d1bd', shirt: '#7c5cbf', pants: '#2b2b3a', shoes: '#f5efe6', hair: 'bangs', hairC: '#a78bfa', lashes: true, blush: true },
  gramps: { skin: '#e8c4a6', shirt: '#9aa3ad', pants: '#4a4f57', shoes: '#3a2a20', hair: 'bald', hairC: '#f2f2f2', glasses: true },
  jay: { skin: '#a0673f', shirt: '#e63946', pants: '#1f2b44', shoes: '#ffffff', hair: 'cap', hairC: '#1d4e89' },
  dez: { skin: '#9a9aa8', shirt: '#f28c28', pants: '#1b2440', shoes: '#f5efe6', hair: 'ears', hairC: '#5e5e6e', mask: true, nose: true, tail: true, hood: true, browC: '#f5efe6' },
};

const EXTRA_SHIRTS = ['#e63946', '#2a9d8f', '#f4a261', '#3d5a80', '#ffd166', '#9b8ac4', '#06d6a0', '#ef476f', '#ffffff', '#222831', '#8ecae6'];
const EXTRA_PANTS = ['#264653', '#22252b', '#3a3f8f', '#5a4632', '#1d3557', '#6c757d'];
const EXTRA_SKIN = ['#f3d3b8', '#e8b896', '#c68a63', '#a0673f', '#8d5a3b', '#6b4226'];
const EXTRA_HAIR = ['short', 'long', 'bun', 'spiky', 'cap', 'bangs'];
const EXTRA_HAIRC = ['#1a1a1a', '#3b2418', '#7a4a20', '#e9c46a', '#d62828', '#2b2b2b', '#f4a6c0'];
function extraLook(n) {
  const pick = (a, k) => a[(n * 7 + k * 13) % a.length];
  return { skin: pick(EXTRA_SKIN, 1), shirt: pick(EXTRA_SHIRTS, 2), pants: pick(EXTRA_PANTS, 3), shoes: pick(['#ffffff', '#111111', '#e63946'], 4), hair: pick(EXTRA_HAIR, 5), hairC: pick(EXTRA_HAIRC, 6), lashes: n % 3 === 0 };
}
function makePerson(id) {
  const o = CAST[id] || (id.startsWith('extra') ? extraLook(+id.slice(5)) : CAST.marcus); const g = new THREE.Group(); scene.add(g);
  const faces = {}; for (const e of ['neutral', 'neutral_blink', 'talk', 'shocked', 'angry', 'angry_blink', 'smug', 'smug_blink']) faces[e] = faceTex(o, e);
  const sk = M(o.skin); const faceMat = new THREE.MeshStandardMaterial({ map: faces.neutral, roughness: .8 });
  const hip = new THREE.Group(); hip.position.y = 2; g.add(hip);
  box(1.7, 1.9, 1, o.shirt, 0, 1, 0, hip);
  if (o.hood) { box(1.5, .5, .9, o.hoodC || '#d9731a', 0, 2.1, -.45, hip); box(.09, .55, .06, '#f5efe6', -.25, 1.5, .52, hip, { cast: false }); box(.09, .55, .06, '#f5efe6', .25, 1.5, .52, hip, { cast: false }); }
  const headG = new THREE.Group(); headG.position.y = 2.05; hip.add(headG);
  box(1.55, 1.5, 1.5, [sk, sk, sk, sk, faceMat, sk], 0, .75, 0, headG);
  const hc = o.hairC;
  if (o.hair === 'bun') { box(1.65, .45, 1.65, hc, 0, 1.6, 0, headG); box(1.65, 1.2, .3, hc, 0, .95, -.72, headG); box(.85, .75, .85, hc, 0, 2.1, -.25, headG); }
  else if (o.hair === 'long') { box(1.65, .45, 1.65, hc, 0, 1.6, 0, headG); box(1.7, 2.6, .35, hc, 0, .3, -.72, headG); box(.3, 2.2, 1.4, hc, -.84, .5, -.1, headG); box(.3, 2.2, 1.4, hc, .84, .5, -.1, headG); box(1.2, .3, .2, hc, .1, 1.35, .76, headG); }
  else if (o.hair === 'ears') { box(.5, .6, .3, hc, -.55, 1.75, 0, headG); box(.5, .6, .3, hc, .55, 1.75, 0, headG); box(.25, .3, .1, '#f5efe6', -.55, 1.7, .16, headG, { cast: false }); box(.25, .3, .1, '#f5efe6', .55, 1.7, .16, headG, { cast: false }); }
  else if (o.hair === 'spiky') { box(1.66, .4, 1.66, hc, 0, 1.6, 0, headG); for (let k = 0; k < 7; k++) { const sp = box(.5, .8, .5, hc, -.6 + (k % 4) * .4, 1.95 + (k > 3 ? .1 : 0), (k > 3 ? -.3 : .35), headG); sp.rotation.z = (k % 2 ? .35 : -.35); sp.rotation.x = k > 3 ? -.3 : .4; } box(1.66, .5, .3, hc, 0, 1.3, .7, headG); box(.3, 1.1, 1.5, hc, -.84, 1.1, -.05, headG); box(.3, 1.1, 1.5, hc, .84, 1.1, -.05, headG); }
  else if (o.hair === 'bangs') { box(1.68, .5, 1.68, hc, 0, 1.62, 0, headG); box(1.68, .55, .3, hc, 0, 1.25, .72, headG); box(1.72, 2.9, .4, hc, 0, .2, -.7, headG); box(.32, 2.6, 1.5, hc, -.86, .4, -.05, headG); box(.32, 2.6, 1.5, hc, .86, .4, -.05, headG); }
  else if (o.hair === 'bald') { box(.3, .5, 1.3, hc, -.8, 1.05, -.05, headG); box(.3, .5, 1.3, hc, .8, 1.05, -.05, headG); box(1.62, .3, .3, hc, 0, 1.0, -.72, headG); }
  else if (o.hair === 'cap') { box(1.66, .5, 1.66, hc, 0, 1.68, 0, headG); box(1.5, .14, .9, hc, 0, 1.45, 1.1, headG); box(1.6, .3, .25, '#1a1a1a', 0, 1.25, -.7, headG); }
  else box(1.62, .38, 1.62, hc, 0, 1.6, 0, headG);
  if (o.earrings) { box(.15, .3, .15, '#ffd23f', -.82, .45, .1, headG, { cast: false }); box(.15, .3, .15, '#ffd23f', .82, .45, .1, headG, { cast: false }); }
  const limb = (x, y, c, len, wdt) => { const p = new THREE.Group(); p.position.set(x, y, 0); hip.add(p); box(wdt, len, .7, c, 0, -len / 2, 0, p); return p; };
  const aL = limb(-1.15, 1.8, o.shirt, 1.65, .55), aR = limb(1.15, 1.8, o.shirt, 1.65, .55);
  box(.5, .45, .6, o.skin, 0, -1.8, 0, aL); box(.5, .45, .6, o.skin, 0, -1.8, 0, aR);
  const lL = limb(-.43, .05, o.pants, 2.05, .65), lR = limb(.43, .05, o.pants, 2.05, .65);
  box(.72, .35, 1, o.shoes, 0, -2.1, .14, lL); box(.72, .35, 1, o.shoes, 0, -2.1, .14, lR);
  if (o.chain) box(.95, .12, .1, '#ffd23f', 0, 1.6, .52, hip, { cast: false });
  if (o.phone) box(.5, .85, .12, '#111', 0, -2.15, .36, aR);
  let tail = null;
  if (o.tail) { tail = new THREE.Group(); tail.position.set(0, .3, -.5); hip.add(tail); for (let i = 0; i < 5; i++) box(.5, .5, .55, i % 2 ? '#2b2b33' : '#9a9aa8', 0, -.1 * i, -.5 * i, tail); tail.rotation.x = -.5; }
  return { id, g, hip, headG, aL, aR, lL, lR, tail, faceMat, faces, expr: 'neutral' };
}
const people = {};
function person(key, id) { if (!people[key]) people[key] = makePerson(id); return people[key]; }

const EXPR = { main: 'neutral', boyfriend: 'neutral', bestie: 'neutral', neutral: 'neutral', shocked: 'shocked', angry: 'angry', smug: 'smug' };
function parseAsset(a) { const [id, e] = a.split('_'); return { id, expr: EXPR[e] || 'neutral' }; }

// pose targets per expression: [aL.x, aL.z, aR.x, aR.z, hip lean x, head tilt z]
const POSES = {
  neutral: [0, .08, 0, -.08, 0, 0],
  talk: [0, .1, -.7, -.25, 0, .04],
  shocked: [0, 2.55, 0, -2.55, -.12, 0],
  angry: [-.25, .7, -.25, -.7, .12, 0],
  smug: [-1.35, .95, -1.35, -.95, -.05, .14],
};
// talking and listening are not one frozen pose: each character cycles through gestures on a beat
// (left arm z > 0 swings the hand inward, right arm z < 0 swings it inward)
const GEST = {
  talk: [[0, .1, -.75, -.25, .03, .04], [-.55, -.4, -.55, .4, .05, 0], [0, .08, -1.55, .05, .08, -.05], [-.35, -.75, -.35, .75, -.02, .16], [-.9, .3, -.2, -.15, .04, .06]],
  angry: [[-.25, .7, -.25, -.7, .12, 0], [0, .08, -1.6, .1, .16, -.06], [-.2, -.2, -2.5, -.25, .1, .05], [-.25, .7, -.25, -.7, .14, -.08]],
  shocked: [[0, 2.55, 0, -2.55, -.12, 0], [-.6, -.9, -.6, .9, -.18, .05], [0, 2.55, 0, -2.55, -.1, -.05]],
  smug: [[-1.35, .95, -1.35, -.95, -.05, .14], [-1.35, .95, -1.35, -.95, -.05, -.06]],
  neutral: [[0, .08, 0, -.08, 0, 0], [-.15, .15, -.15, -.15, 0, .08], [0, .06, 0, -.06, .02, -.05]],
};
const smooth = x => x * x * (3 - 2 * x);
function gestureTarget(pose, t, phase) {
  const G = GEST[pose]; if (!G) return POSES[pose];
  const beat = pose === 'talk' ? 1.1 : pose === 'neutral' ? 2.6 : 1.6;
  const u = (t + phase * .7) / beat, b = Math.floor(u), f = u - b;
  const A = G[(b * 3 + Math.floor(phase)) % G.length], B = G[((b + 1) * 3 + Math.floor(phase)) % G.length];
  const m = smooth(clamp((f - .7) / .3));
  return A.map((v, k) => lerp(v, B[k], m));
}
function applyPose(p, pose, k, t, phase) {
  const P = gestureTarget(pose, t, phase);
  p.aL.rotation.x = lerp(p.aL.rotation.x, P[0], k); p.aL.rotation.z = lerp(p.aL.rotation.z, P[1], k);
  p.aR.rotation.x = lerp(p.aR.rotation.x, P[2], k); p.aR.rotation.z = lerp(p.aR.rotation.z, P[3], k);
  p.hip.rotation.x = lerp(p.hip.rotation.x, P[4], k); p.headG.rotation.z = lerp(p.headG.rotation.z, P[5], k);
  // life: breathing, weight shift, head look-around, nods while talking
  p.hip.position.y = 2 + Math.sin(t * 2.2 + phase) * .04;
  p.hip.rotation.z = Math.sin(t * .7 + phase) * .03;
  p.headG.rotation.y = Math.sin(t * .9 + phase) * .12;
  p.headG.rotation.x = 0;
  if (pose === 'talk') { p.aR.rotation.x += Math.sin(t * 7 + phase) * .18; p.aL.rotation.x += Math.sin(t * 5.3 + phase) * .08; p.headG.rotation.x = Math.sin(t * 6.5 + phase) * .07; p.hip.position.y += Math.abs(Math.sin(t * 6.5 + phase)) * .05; }
  if (pose === 'angry') { p.headG.rotation.y += Math.sin(t * 9) * .08; p.aR.rotation.x += Math.sin(t * 11) * .1; }
  if (pose === 'shocked') { p.aL.rotation.z += Math.sin(t * 14) * .06; p.aR.rotation.z -= Math.sin(t * 14) * .06; }
  if (pose === 'neutral') p.headG.rotation.x = Math.max(0, Math.sin(t * 3 + phase)) * .1; // listening nods
  if (p.tail) p.tail.rotation.y = Math.sin(t * 3 + phase) * .4;
}
function walkCycle(p, t, amt) {
  const a = Math.sin(t * 11) * .7 * amt;
  p.lL.rotation.x = -a; p.lR.rotation.x = a; p.aL.rotation.x = a * .8; p.aR.rotation.x = -a * .8;
  p.hip.position.y += Math.abs(Math.sin(t * 11)) * .15 * amt;
}
function resetLegs(p) { p.lL.rotation.x = p.lR.rotation.x = 0; }


// ------------------------------------------------------------ crowds (background extras)
const CROWD = { dining: 0, street: 9, street_night: 4, school_ext: 12, school: 6, restaurant: 5, office: 4, sky: 0, room: 0, studio: 0, space: 0, desert: 0 };
const crowds = {};
function crowdFor(set) {
  if (crowds[set]) return crowds[set];
  const n = CROWD[set] ?? 0; const list = [];
  for (let k = 0; k < n; k++) {
    const p = makePerson('extra' + (k + set.length * 5));
    const walker = k % 3 === 0;
    list.push({ p, x: -16 + (k * 37 % 32), z: -3.5 - (k * 23 % 9) * .9, walker, dir: k % 2 ? 1 : -1, speed: .9 + (k % 4) * .25, phase: k * 1.3, ry: (k % 5 - 2) * .35 });
    p.g.scale.setScalar(.95 + (k % 3) * .05);
  }
  crowds[set] = list; return list;
}
function animateCrowd(set, t) {
  for (const k in crowds) if (k !== set) for (const c of crowds[k]) c.p.g.visible = false;
  for (const c of crowdFor(set)) {
    const p = c.p; p.g.visible = true;
    applyPose(p, (Math.floor(t / 2.5 + c.phase) % 4 === 0) ? 'talk' : 'neutral', .2, t, c.phase);
    resetLegs(p);
    let x = c.x;
    if (c.walker) { x = ((c.x + c.dir * c.speed * t * 2 + 30) % 60 + 60) % 60 - 30; walkCycle(p, t + c.phase, 1); p.g.rotation.y = c.dir > 0 ? Math.PI / 2 : -Math.PI / 2; }
    else p.g.rotation.y = c.ry;
    p.g.position.set(x, 0, c.z);
  }
}

// ------------------------------------------------------------ timeline + director
let TL = null;
const SHOTS = ['wide', 'medium', 'two', 'low', 'medium', 'high', 'two', 'medium', 'wide', 'low'];
window.setup = function (timeline) {
  TL = timeline;
  for (const s of TL.scenes) {
    s.cast = (s.chars || []).map((c, i) => ({ ...parseAsset(c[0]), x: c[1], scale: c[2] || 1, slot: i }));
    const seen = {};
    for (const c of s.cast) { seen[c.id] = (seen[c.id] || 0) + 1; c.key = c.id + (seen[c.id] > 1 ? '#' + seen[c.id] : ''); }
  }
  // pre-build everything used so the first frames do not stall
  for (const s of TL.scenes) { useSet(s.bg || 'studio'); crowdFor(s.bg || 'studio'); for (const c of s.cast) person(c.key, c.id); }
  // mark the first scene in each new location so the director opens it with an establishing shot
  TL.scenes.forEach((s, i) => { s.newPlace = i === 0 || (s.bg || 'studio') !== (TL.scenes[i - 1].bg || 'studio'); });
  // no back-to-back close-ups: the second one becomes a slow push on a medium so bodies and sets stay visible
  let prev = '';
  TL.scenes.forEach((s, i) => {
    let sh = shotFor(s, i);
    if (sh === 'close' && prev === 'close') { if (s.camera === 'punch') s.camera = 'push'; s.shot = sh = 'medium'; }
    prev = sh;
  });
  return true;
};

function shotFor(s, i) {
  if (s.shot) return s.shot;
  const n = s.cast.length;
  if (s.newPlace && i > 0 && s.camera !== 'punch' && (s.t1 - s.t0) > 1.2) return 'establish';
  if (n === 2 && i % 4 === 3 && s.camera !== 'punch') return 'ots';
  if (n === 0) return i % 2 ? 'high' : 'wide';
  if (s.camera === 'punch') return 'close';
  if (i === 0 && n > 1) return TL.seed % 2 ? 'two' : 'medium';
  if (n === 1) return ['medium', 'low', 'medium', 'wide', 'medium', 'close'][i % 6];
  return SHOTS[(i * 3 + (TL.seed || 0)) % SHOTS.length];
}
const tmpV = new THREE.Vector3();

window.renderAt = function (t) {
  const scs = TL.scenes; let i = 0;
  while (i + 1 < scs.length && scs[i + 1].t0 <= t) i++;
  const s = scs[i]; const lt = t - s.t0; const dur = Math.max(.3, s.t1 - s.t0);
  useSet(s.bg || 'studio');
  if (activeSet === 'dining') for (const b of TWINKLE) b.m.emissiveIntensity = .6 + 2.2 * (.5 + .5 * Math.sin(t * b.sp + b.ph)) ** 2;
  for (const k in people) people[k].g.visible = false;
  animateCrowd(s.bg || 'studio', t);

  // focus character: whoever changes face, then whoever speaks, then the first
  const sw = s.swap; let focus = 0;
  if (sw && sw.index < s.cast.length) focus = sw.index; else if (typeof s.speaker === 'number' && s.speaker < s.cast.length) focus = s.speaker;
  else if (s.bubble && typeof s.bubble.who === 'number' && s.bubble.who < s.cast.length) focus = s.bubble.who;
  const swapT = sw ? (sw.at ?? .5) * dur : 1e9;

  const heads = [], faces = [];
  s.cast.forEach((c, ci) => {
    const p = person(c.key, c.id); p.g.visible = true;
    let x = (c.x - .5) * 8.5; let y = 0; const phase = ci * 1.7 + i;
    const n = s.cast.length;
    // turn toward the nearest other character, still open to camera
    let ry = 0; if (n > 1) { const others = s.cast.filter((_, k) => k !== ci); const ox = (others[0].x - .5) * 8.5; const isSpk = ci === focus; ry = (ox > x ? 1 : -1) * (isSpk ? .45 : .8); }
    let expr = c.expr;
    if (sw && sw.index === ci && lt >= swapT) expr = parseAsset(sw.to).expr;
    const speaking = ((s.bubble && s.bubble.who === ci) || s.speaker === ci) && lt > .15;
    let pose = expr === 'neutral' && speaking ? 'talk' : expr;
    // pose blend in at scene start and at swap
    const since = lt >= swapT && sw && sw.index === ci ? lt - swapT : lt;
    applyPose(p, pose, i === 0 && lt < .02 ? 1 : clamp(.25 + since * 4), t, phase);
    resetLegs(p);
    // motions
    // new location: the last character in the line-up walks into frame while the camera establishes
    if (!s.motion && s.newPlace && i > 0 && ci === n - 1 && dur > 1.5 && lt < .9) {
      const k = clamp(lt / .9); const side = x < 0 ? -1 : 1;
      x += side * (1 - easeOut(k)) * 7; walkCycle(p, t, 1 - k * k); ry = lerp(-side * 1.4, ry, easeOut(k));
    }
    if (s.motion === 'slide_in') {
      const k = clamp(lt / .6); const side = x < 0 ? -1 : 1;
      if (k < 1) { x += side * (1 - easeOut(k)) * 10; walkCycle(p, t, 1 - k); ry = -side * 1.2 * (1 - k) + ry * k; }
    } else if (s.motion === 'jump') {
      y += Math.max(0, Math.sin(clamp(lt / .55) * Math.PI)) * 1.8;
    } else if (s.motion === 'shiver') {
      x += Math.sin(t * 60 + ci) * .06; p.aL.rotation.set(-1.35, 0, .95); p.aR.rotation.set(-1.35, 0, -.95);
    }
    if (sw && sw.index === ci && lt >= swapT && lt - swapT < .3) y += Math.sin((lt - swapT) / .3 * Math.PI) * .6; // reaction hop
    // face: blink every few seconds, mouth flap when speaking
    let fe = expr;
    if (speaking && expr === 'neutral') fe = Math.floor(t * 8) % 2 ? 'talk' : 'neutral';
    else if ((t + phase) % 3.1 < .12 && p.faces[expr + '_blink']) fe = expr + '_blink';
    if (p.faceMat.map !== p.faces[fe]) { p.faceMat.map = p.faces[fe]; p.faceMat.needsUpdate = true; }
    const sc = c.id === 'dez' && c.scale >= 1.4 ? 1.1 : 1;
    p.g.scale.setScalar(sc); p.g.position.set(x, y, 0); p.g.rotation.y = ry;
    p.headG.getWorldPosition(tmpV);
    const hb = tmpV.clone(), hc = tmpV.clone(); hc.y += .75 * sc; // head bottom and face centre
    tmpV.y += 2.0 * sc;
    heads.push(tmpV.clone()); faces.push([hc, hb]);
  });

  // ---------- camera
  const shot = shotFor(s, i);
  const xs = s.cast.map(c => (c.x - .5) * 8.5);
  const cx = xs.length ? (Math.min(...xs) + Math.max(...xs)) / 2 : 0;
  const fx = xs.length ? xs[focus] : 0;
  const side = (i % 2 ? 1 : -1);
  let pos, look, fov = 42;
  const spread = xs.length > 1 ? Math.max(...xs) - Math.min(...xs) : 0;
  // framing is computed from where heads actually are, so tall/scaled characters never get their heads cut off
  const hT = heads.length ? heads[focus].y : 6, hMax = heads.length ? Math.max(...heads.map(v => v.y)) : 6;
  const TAN = f => Math.tan(f * Math.PI / 360);
  const frameV = (top, bot, f) => ({ cy: (top + bot) / 2, d: (top - bot) / 2 / TAN(f) });          // fit a vertical span
  const fitW = (half, f) => half / (TAN(f) * W / H);                                                  // fit a horizontal half-width
  if (shot === 'establish') { const e = easeIO(clamp(lt / Math.min(dur, 2.2))); const z = Math.max(17 + spread * .6, fitW(spread / 2 + 3, 48)); pos = [lerp(cx - side * 10, cx + side * 3, e), lerp(18, 6, e), lerp(38, z, e)]; look = [cx, lerp(6, 3.8, e), 0]; fov = 48; }
  else if (shot === 'ots' && xs.length > 1) { const o2 = xs[(focus + 1) % xs.length]; fov = 40; const F = frameV(hT + 1.6, hT - 5.2, fov); pos = [o2 + (o2 > fx ? 1.8 : -1.8), F.cy + 1.0, Math.max(6.5, F.d * .85)]; look = [fx, F.cy, 0]; }
  else if (shot === 'wide') { fov = 46; const F = frameV(hMax + 3.5, -1.2, fov); const z = Math.max(F.d, fitW(spread / 2 + 3.5, fov)); pos = [cx + side * 3, F.cy + 1.8, z]; look = [cx, F.cy, 0]; }
  else if (shot === 'high') { fov = 46; const F = frameV(hMax + 2, -1, fov); pos = [cx + side * 2, F.cy + 8, Math.max(F.d, fitW(spread / 2 + 3, fov))]; look = [cx, 2.5, 0]; }
  else if (shot === 'low') { fov = 46; const F = frameV(hT + 2.4, -.5, fov); pos = [fx + side * 2.5, 1.5, Math.max(F.d + 1, 11 + spread * .3)]; look = [fx, F.cy + .4, 0]; }
  else if (shot === 'close') { fov = 36; const F = frameV(hT + 1.7, hT - 4.3, fov); pos = [fx + side * .8, F.cy + .5, F.d]; look = [fx, F.cy, 0]; }
  else if (shot === 'two' && xs.length > 1) { const other = xs[(focus + 1) % xs.length]; fov = 44; const F = frameV(hMax + 1.8, hT - 5.6, fov); const z = Math.max(F.d, fitW(Math.abs(other - fx) / 2 + 2.2, fov)); pos = [other + (other - fx) * .25, F.cy + .8, z]; look = [(fx * 2 + other) / 3, F.cy, 0]; }
  else { fov = 40; const F = frameV(hMax + 2.2, -.6, fov); const z = Math.max(F.d, xs.length > 1 ? fitW(spread / 2 + 2.6, fov) : 0); pos = [fx + side * 1.2, F.cy + .9, z]; look = [xs.length > 1 ? (fx * 2 + cx) / 3 : fx, F.cy, 0]; }
  // constant gentle drift so no frame is static
  const k = lt / dur;
  let dolly = .1 * k, truck = side * .5 * (k - .5);
  if (s.camera === 'push') dolly = .25 * easeIO(k);
  pos = [pos[0] + truck, pos[1], pos[2]];
  const P = new THREE.Vector3(...pos), L = new THREE.Vector3(...look);
  P.lerp(L, dolly);
  if (s.camera === 'punch') { // start a medium shot, slam into the close-up
    const from = new THREE.Vector3(fx + side * 1.2, P.y, P.z + 7); P.copy(from.lerp(P, easeBack(lt / .22))); }
  if (s.camera === 'whip' && lt < .3) { const e = 1 - easeOut(lt / .3); L.x += side * 14 * e; }
  if (i === 0 && t < .5) fov /= 1.12 - .12 * (t / .5); // hook punch-in
  const shake = (s.camera === 'shake' || s.camera === 'punch') ? Math.max(0, 1 - lt / .45) * .22 : 0;
  const swShake = sw && lt >= swapT && lt - swapT < .3 ? (1 - (lt - swapT) / .3) * .12 : 0;
  const a = shake + swShake;
  if (a) { P.x += Math.sin(t * 90) * a; P.y += Math.cos(t * 77) * a; }
  cam.position.copy(P); rim.target.position.copy(L); rim.position.set(L.x - (P.x - L.x) * .6 - side * 4, L.y + 9, L.z - (P.z - L.z) * .9 - 6); fill.position.copy(P).add(new THREE.Vector3(0, 3, 0)); fill.target.position.copy(L); cam.fov = fov; cam.lookAt(L); cam.updateProjectionMatrix();
  renderer.render(scene, cam);
  // screen positions of each head top, for speech bubbles
  // plus each face centre and its half-height on screen, so overlays can keep props off faces
  const hs = heads.map((v, k) => {
    const q = v.clone().project(cam), c = faces[k][0].clone().project(cam), d = faces[k][1].clone().project(cam);
    return [(q.x + 1) / 2, (1 - q.y) / 2, q.z < 1 ? 1 : 0, (c.x + 1) / 2, (1 - c.y) / 2, Math.abs(c.y - d.y) / 2];
  });
  if (window.WANT_IMAGE) return { heads: hs, img: canvas.toDataURL('image/jpeg', .94) };
  return hs;
};
window.stageReady = true;
