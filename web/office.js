/* The office. It only shows what Python says: every state comes from set_ais / update_ai.
   Where a free robot wanders is decoration; working, resting and off are never made up here. */
"use strict";

const $ = id => document.getElementById(id);
const stage = $("stage"), room = $("room"), g = room.getContext("2d");
const calm = matchMedia("(prefers-reduced-motion: reduce)");

let bridge = null, assistant = "Tala", awake = true;
let picked = null;
const ais = new Map();          // id -> what Python told us
const bots = new Map();         // id -> where the robot is on screen

// ================================================================ the room, in dots
/* The room is planned on 320 x 200 dots. The window shows it at a whole-number zoom and draws
   more wall and floor around it, so dots stay square and nothing is cut off. */
const W = 320, H = 200, WALL = 50;
const DESK_X = [34, 82, 130, 178], DESK_Y = [110, 162], HALL = 207;
const SOFAS = [[240, 86], [286, 86], [236, 120], [290, 120], [240, 154], [286, 154], [240, 184], [286, 184]];
const FREE = [[40, 68], [104, 68], [165, 68], [HALL, 76], [HALL, 118], [HALL, 160], [30, 186], [100, 186], [168, 186]];

let zoom = 3, ratio = 1, viewW = W, viewH = H, camX = 0, camY = 0;
const back = document.createElement("canvas"), b = back.getContext("2d");

const box = (c, colour, x, y, w, h) => { c.fillStyle = colour; c.fillRect(x, y, w, h); };

function fit() {
  const area = stage.getBoundingClientRect();
  ratio = devicePixelRatio || 1;
  const w = Math.max(1, Math.round(area.width * ratio)), h = Math.max(1, Math.round(area.height * ratio));
  zoom = Math.max(1, Math.floor(Math.min(w / (W - 16), h / (H - 16))));
  viewW = Math.ceil(w / zoom); viewH = Math.ceil(h / zoom);
  camX = Math.round((W - viewW) / 2); camY = Math.round((H - viewH) / 2);
  for (const c of [room, back]) { c.width = viewW; c.height = viewH; }
  room.style.width = viewW * zoom / ratio + "px";
  room.style.height = viewH * zoom / ratio + "px";
  g.setTransform(1, 0, 0, 1, -camX, -camY);
  b.setTransform(1, 0, 0, 1, -camX, -camY);
  drawBack();
}

function drawBack() {
  const left = camX, right = camX + viewW, top = camY, bottom = camY + viewH;
  // wall
  box(b, "#2B5C68", left, top, viewW, WALL - top);
  for (let x = Math.floor(left / 16) * 16; x < right; x += 16) box(b, "#285662", x, top, 8, WALL - top);
  box(b, "#214853", left, 37, viewW, 10); box(b, "#4C8894", left, 36, viewW, 1); box(b, "#163640", left, 47, viewW, 3);
  // office tiles on the left, warm wood in the lounge
  for (let y = WALL; y < bottom; y += 16) for (let x = Math.floor(left / 16) * 16; x < 214; x += 16) {
    box(b, (x / 16 + (y - WALL) / 16) & 1 ? "#35616B" : "#305962", x, y, 16, 16);
    box(b, "#3D6B76", x, y, 16, 1);
  }
  box(b, "#6B4637", 214, WALL, right - 214, bottom - WALL);
  for (let y = WALL, row = 0; y < bottom; y += 7, row++) {
    box(b, "#5C3B2F", 214, y + 6, right - 214, 1);
    for (let x = 214 + row * 29 % 41; x < right; x += 41) box(b, "#5C3B2F", x, y, 1, 6);
  }
  box(b, "#C98A55", 212, WALL, 2, bottom - WALL);
  box(b, "#0F2A33", left, WALL, viewW, 2);
  // rug
  box(b, "#D9A441", 222, 98, 82, 32); box(b, "#7A3350", 224, 100, 78, 28);
  for (let x = 228; x < 300; x += 8) { box(b, "#A34A66", x, 103, 4, 2); box(b, "#A34A66", x + 4, 123, 4, 2); }
  // window frames; the sky inside moves, so it is drawn later
  for (const [x, w] of WINDOWS) { box(b, "#0F2A33", x - 3, 9, w + 6, 27); box(b, "#C98A55", x - 2, 10, w + 4, 25); box(b, "#E3B27C", x - 4, 34, w + 8, 3); }
  // shelf with books
  box(b, "#4A2E24", 270, 16, 40, 36); box(b, "#8A5A3C", 271, 17, 38, 33);
  for (let shelf = 0; shelf < 3; shelf++) {
    box(b, "#3A231B", 273, 19 + shelf * 11, 34, 8);
    ["#F2603C", "#5B8DEF", "#FFD84D", "#6EE7B7", "#E6F1F0", "#A46BE8", "#F2603C", "#5B8DEF"].forEach((c, i) => {
      if ((i + shelf * 3) % 7 !== 5) box(b, c, 274 + i * 4, 20 + shelf * 11 + (i * 5 + shelf) % 3, 3, 7 - (i * 5 + shelf) % 3);
    });
  }
}

const WINDOWS = [[20, 52], [92, 52]];

function drawSky(t) {
  const now = new Date(), hour = now.getHours() + now.getMinutes() / 60;
  const night = hour < 5.2 || hour >= 18.7, dawn = hour >= 5.2 && hour < 7, dusk = hour >= 17 && hour < 18.7;
  const [high, mid, low] = night ? ["#0B1433", "#14204A", "#23306A"] : dawn ? ["#3B3A73", "#B4627A", "#FFB27A"]
    : dusk ? ["#3A2F6B", "#C4567A", "#FF9A5C"] : ["#58B5E8", "#7CCBF0", "#A9E0F5"];
  WINDOWS.forEach(([x, w], n) => {
    g.save(); g.beginPath(); g.rect(x, 12, w, 21); g.clip();
    box(g, high, x, 12, w, 8); box(g, mid, x, 20, w, 7); box(g, low, x, 27, w, 6);
    if (night) for (let i = 0; i < 9; i++) { if (calm.matches || Math.sin(t * 1.5 + i * 2 + n) > -0.6) box(g, "#E6F1F0", x + (i * 23 + n * 11) % w, 13 + i * 7 % 10, 1, 1); }
    else for (let i = 0; i < 2; i++) {
      const cx = x - 16 + ((calm.matches ? 0 : t * 1.2) + i * 38 + n * 20) % (w + 32) | 0;
      box(g, "#FFFFFF", cx, 16 + i * 5, 12, 3); box(g, "#FFFFFF", cx + 3, 14 + i * 5, 6, 2);
    }
    for (let i = 0; i < 9; i++) {
      const tall = 4 + (i * 7 + n * 5) % 8;
      box(g, night ? "#060B1E" : dawn || dusk ? "#2A1F47" : "#4E8FB5", x + i * 6, 33 - tall, 6, tall);
      if (night || dusk) for (let k = 2; k < tall - 1; k += 3) if ((i + k + n) % 3) box(g, "#FFD84D", x + i * 6 + 1 + k % 3, 33 - tall + k, 1, 1);
    }
    box(g, "#C98A55", x + (w >> 1) - 1, 12, 2, 21);
    g.restore();
  });
  // clock with the real time
  box(g, "#0F2A33", 163, 13, 15, 15); box(g, "#F3F7F6", 164, 14, 13, 13);
  for (const [x, y] of [[164, 14], [176, 14], [164, 26], [176, 26]]) box(g, "#0F2A33", x, y, 1, 1);
  hand(hour / 12, 3, "#12303A"); hand(now.getMinutes() / 60, 5, "#D9432B");
}

function hand(turn, length, colour) {
  for (let i = 0; i <= length; i++) box(g, colour, Math.round(170 + Math.sin(turn * 2 * Math.PI) * i), Math.round(20 - Math.cos(turn * 2 * Math.PI) * i), 1, 1);
}

// A parol, the Filipino star lantern: "Tala" means bright star.
function drawParol(t) {
  const on = calm.matches ? 0 : Math.floor(t * 1.5) % 3, c = ["#FFB454", "#F2603C", "#6EE7B7"];
  box(g, "#0F2A33", 196, camY, 1, 14 - camY);
  [1, 1, 3, 11, 9, 7, 7, 9].forEach((w, y) => box(g, c[(on + (y > 4 ? 1 : 0)) % 3], 196 - (w >> 1), 14 + y, w, 1));
  box(g, c[(on + 1) % 3], 191, 22, 3, 2); box(g, c[(on + 1) % 3], 199, 22, 3, 2);
  box(g, "#FFF1DC", 195, 18, 3, 3);
  box(g, c[(on + 2) % 3], 192, 25, 1, 5); box(g, c[(on + 2) % 3], 200, 25, 1, 5);
}

// ================================================================ furniture
function drawDesk(x, y, id, t) {
  const ai = ais.get(id), look = Robots.look(id), busy = ai.state === "working";
  box(g, "rgba(10,26,32,.35)", x - 22, y - 1, 45, 3);
  box(g, "#0A1A20", x - 22, y - 18, 44, 19);
  box(g, "#D9A066", x - 21, y - 17, 42, 8); box(g, "#EDBE86", x - 21, y - 17, 42, 1);
  box(g, "#9C6440", x - 21, y - 9, 42, 9); box(g, "#7E4E32", x - 21, y - 1, 42, 1);
  box(g, look.paint.a, x - 21, y - 9, 42, 1);
  // screen: code runs only while a real job runs
  box(g, "#0A1A20", x - 22, y - 30, 12, 15); box(g, "#C9D3D6", x - 21, y - 29, 10, 11); box(g, "#8FA2A8", x - 18, y - 18, 4, 2);
  box(g, busy ? "#0F2A33" : ai.state === "off" ? "#1A2529" : "#234C57", x - 20, y - 28, 8, 8);
  if (busy) for (let i = 0; i < 4; i++) {
    const line = i + Math.floor(calm.matches ? 0 : t * 6);
    box(g, i % 2 ? look.glow : "#6EE7B7", x - 19 + line % 3, y - 27 + i * 2, 2 + line * 7 % 4, 1);
  } else if (ai.state !== "off") box(g, "#6EE7B7", x - 19, y - 22, 1, 1);
  // keyboard
  box(g, "#0A1A20", x - 7, y - 14, 15, 4); box(g, "#E6F1F0", x - 6, y - 13, 13, 2);
  for (let i = 0; i < 6; i++) box(g, "#8FA2A8", x - 5 + i * 2, y - 12, 1, 1);
  drawToy(look.desk, x + 15, y - 11, t);
}

// Something small and personal on each desk; (x, y) is its bottom centre.
function drawToy(kind, x, y, t) {
  const p = (c, dx, dy, w, h) => box(g, c, x + dx, y + dy, w, h);
  const wave = calm.matches ? 0 : Math.floor(t * 3) % 2;
  if (kind === "stars") { p("#33457F", -2, -3, 5, 3); p("#FFE9A8", 0, -9, 1, 5); p("#FFE9A8", -2, -7, 5, 1); }
  else if (kind === "trophy") { p("#6E1F16", -2, -2, 5, 2); p("#FFC44D", 0, -4, 1, 2); p("#FFC44D", -2, -8, 5, 4); p("#FFF1DC", -1, -7, 1, 2); }
  else if (kind === "cables") { p("#10242A", -4, -5, 8, 5); p("#6EE7B7", -3 + wave * 2, -4, 1, 1); p("#FFB454", 1, -4, 1, 1); p("#5A6B7B", -3, -9, 1, 4); p("#5A6B7B", 2, -9, 1, 4); }
  else if (kind === "fan") { p("#8FA2A8", -2, -1, 5, 1); p("#8FA2A8", 0, -4, 1, 3); p("#FFB02E", wave ? -3 : 0, -7, wave ? 7 : 1, wave ? 1 : 5); p("#FFB02E", 0, -7, 1, 1); }
  else if (kind === "fish") { p("#9FE8FF", -4, -7, 9, 7); p("#3D6BFF", -4, -5, 9, 5); p("#FFB454", -2 + wave, -3, 3, 2); p("#FFB454", 1 + wave, -4, 1, 1); p("#E6F1F0", -4, -8, 9, 1); }
  else if (kind === "cactus") { p("#C23A22", -2, -3, 5, 3); p("#3FA76A", -1, -9, 3, 6); p("#3FA76A", -3, -7, 1, 2); p("#3FA76A", 3, -8, 1, 3); p("#FFB4C8", 0, -10, 1, 1); }
  else { p("#5A6B7B", -4, -4, 9, 4); p("#F2603C", -4, -5, 9, 1); p("#C9D3D6", -1, -8, 1, 3); p("#C9D3D6", -2, -9, 3, 1); }
}

function drawSofa(x, y) {
  box(g, "rgba(10,26,32,.35)", x - 45, y + 5, 91, 3);
  box(g, "#0A1A20", x - 45, y - 21, 90, 27);
  box(g, "#D9822B", x - 41, y - 20, 82, 14); box(g, "#F0A24A", x - 41, y - 20, 82, 2);
  box(g, "#B5651D", x - 1, y - 18, 1, 12);
  box(g, "#F0A24A", x - 40, y - 7, 39, 6); box(g, "#F0A24A", x + 1, y - 7, 39, 6);
  box(g, "#B5651D", x - 41, y - 1, 82, 5);
  for (const side of [-44, 39]) { box(g, "#E0913A", x + side, y - 13, 5, 18); box(g, "#F7B564", x + side, y - 13, 5, 2); }
}

function drawBag(x, y, colour) {
  box(g, "rgba(10,26,32,.35)", x - 13, y + 2, 27, 3);
  box(g, "#0A1A20", x - 12, y - 8, 24, 12); box(g, "#0A1A20", x - 14, y - 4, 28, 7);
  box(g, colour, x - 11, y - 7, 22, 10); box(g, colour, x - 13, y - 3, 26, 5);
  box(g, "rgba(255,255,255,.25)", x - 10, y - 7, 12, 2);
}

function drawTable(x, y, t) {
  box(g, "#0A1A20", x - 13, y - 9, 26, 11); box(g, "#D9A066", x - 12, y - 8, 24, 6); box(g, "#9C6440", x - 12, y - 2, 24, 3);
  box(g, "#E6F1F0", x - 6, y - 10, 5, 5); box(g, "#5C3B2F", x - 5, y - 10, 3, 1); box(g, "#E6F1F0", x - 1, y - 9, 1, 2);
  box(g, "#F2603C", x + 3, y - 7, 6, 3); box(g, "#FFF1DC", x + 4, y - 7, 1, 3);
  if (!calm.matches) for (let i = 0; i < 2; i++) box(g, "rgba(230,241,240,.6)", x - 5 + i * 2 + Math.round(Math.sin(t * 2 + i)), y - 13 - Math.floor(t * 3 + i * 2) % 4, 1, 1);
}

function drawPlant(x, y) {
  box(g, "#0A1A20", x - 5, y - 9, 11, 10); box(g, "#C9764A", x - 4, y - 8, 9, 8); box(g, "#E39A6C", x - 4, y - 8, 9, 1);
  for (const [dx, dy, w, h] of [[-1, -24, 3, 16], [-6, -20, 5, 3], [-8, -17, 4, 4], [2, -21, 5, 3], [5, -18, 4, 4], [-5, -14, 4, 3], [2, -14, 4, 3]]) {
    box(g, "#1F6B4A", x + dx, y + dy, w, h); box(g, "#3FA76A", x + dx, y + dy, w, 1);
  }
}

function drawJukebox(x, y, t) {
  const on = Sound.playing(), beat = on && !calm.matches ? Sound.beat() : 0, c = ["#FFB454", "#F2603C", "#6EE7B7", "#5B8DEF"];
  box(g, "#0A1A20", x - 11, y - 32, 22, 33); box(g, "#0A1A20", x - 8, y - 35, 16, 4);
  box(g, on ? c[beat % 4] : "#4C616A", x - 10, y - 31, 20, 30); box(g, on ? c[(beat + 1) % 4] : "#5A727C", x - 7, y - 34, 14, 3);
  box(g, "#6E1F2E", x - 7, y - 30, 14, 28); box(g, on ? "#FFF1DC" : "#2B3A40", x - 6, y - 29, 12, 8);
  box(g, "#0A1A20", x - 3, y - 28, 6, 6); box(g, "#F2603C", x - 1 + (beat & 1), y - 26, 1, 1);
  for (let i = 0; i < 4; i++) { const h = on ? 2 + (beat * (i + 3) + i * 5) % 6 : 1; box(g, "#FFD84D", x - 5 + i * 3, y - 5 - h, 2, h); }
  if (on && !calm.matches) for (let i = 0; i < 2; i++) {
    const age = (t * 0.6 + i * 0.5) % 1, nx = Math.round(x + (i ? 12 : -15) + Math.sin(age * 6) * 2), ny = Math.round(y - 30 - age * 14);
    g.globalAlpha = 1 - age; box(g, "#FFE9A8", nx, ny, 2, 2); box(g, "#FFE9A8", nx + 2, ny - 4, 1, 6); box(g, "#FFE9A8", nx + 3, ny - 4, 1, 1); g.globalAlpha = 1;
  }
}
const JUKEBOX = [231, 58];

// ================================================================ the robots
function deskOf(id) {
  const i = [...ais.keys()].indexOf(id);
  return [DESK_X[i % 4], DESK_Y[(i >> 2) % 2]];
}

const seatAt = id => { const [x, y] = deskOf(id); return [x, y - 13]; };
const hallOf = ([x, y]) => (x < HALL && y !== 186 && y !== 68 ? (y < 120 ? 68 : 122) : y);

// Around the furniture: out to the nearest aisle, along the hall, and in again.
function pathTo(from, to) {
  const a = hallOf(from), z = hallOf(to), path = [];
  if (from[1] !== a) path.push([from[0], a]);
  if (a !== z) path.push([HALL, a], [HALL, z]);
  if (to[1] !== z) path.push([to[0], z]);
  path.push(to);
  return path;
}

function send(bot, to, seconds = 0) {
  bot.goal = to;
  bot.path = pathTo([bot.x, bot.y], to);
  let length = 0, at = [bot.x, bot.y];
  for (const p of bot.path) { length += Math.hypot(p[0] - at[0], p[1] - at[1]); at = p; }
  bot.speed = seconds ? Math.max(40, length / seconds) : 34;
  if (calm.matches) { [bot.x, bot.y] = to; bot.path = []; }
}

function freeSpot(list, id) {
  const taken = p => [...bots].some(([other, bot]) => other !== id && bot.goal[0] === p[0] && bot.goal[1] === p[1]);
  const open = list.filter(p => !taken(p));
  return open.length ? open : list;
}

// The state changed, so the robot goes where that state belongs.
function place(id, t) {
  const bot = bots.get(id), state = ais.get(id).state;
  if (state === "working") send(bot, seatAt(id), 0.7);        // quick: real jobs can be short
  else if (state === "off") send(bot, seatAt(id), 1.2);
  else if (state === "cooldown") send(bot, freeSpot(SOFAS, id)[0], 2.2);
  else bot.nextWalk = t + (calm.matches ? 1e9 : 1.5 + Math.random() * 3);
  if (state === "idle" && calm.matches) { const spots = freeSpot(FREE, id); send(bot, spots[0]); }
}

function move(id, bot, dt, t) {
  let left = bot.speed * dt;
  bot.dx = 0;
  while (bot.path.length && left > 0) {
    const [x, y] = bot.path[0], away = Math.hypot(x - bot.x, y - bot.y);
    bot.dx = Math.sign(Math.round(x - bot.x));
    if (away <= left) { bot.x = x; bot.y = y; bot.path.shift(); left -= away; }
    else { bot.x += (x - bot.x) / away * left; bot.y += (y - bot.y) / away * left; left = 0; }
  }
  if (ais.get(id).state === "idle" && !bot.path.length) {
    if (t > bot.nextWalk) {
      const spots = freeSpot(FREE, id);
      send(bot, spots[Math.floor(Math.random() * spots.length)]);
      bot.nextWalk = t + 6 + Math.random() * 8;
    } else if (!calm.matches) bot.dx = Math.round(Math.sin(t * 0.7 + bot.phase) * 1.3);
  }
}

function drawBot(id, bot, t) {
  const ai = ais.get(id), x = Math.round(bot.x), y = Math.round(bot.y), still = calm.matches;
  const there = !bot.path.length, off = ai.state === "off", resting = ai.state === "cooldown" && there;
  const mood = off ? "off" : t < bot.happy ? "happy" : resting ? "sleep" : ai.state === "working" ? "work" : "idle";
  const speed = resting ? 1.2 : 2.6, lift = off && there ? 0 : 4 + (still ? 0 : Math.round(Math.sin(t * speed + bot.phase) * 1.4));
  if (!off || !there) {
    const wide = 9 - (lift > 4 ? 1 : 0);
    box(g, "rgba(10,26,32,.4)", x - wide, y, wide * 2, 2);
    // the little jet that keeps the head up
    if (!still && !resting) for (let i = 0; i < 2; i++) box(g, i ? "#E6F1F0" : Robots.look(id).glow, x - 2 + i * 3 + Math.round(Math.sin(t * 20 + i)), y - lift + Math.floor(t * 12 + i) % 3, 1, 2);
  }
  if (bot.speed > 80 && !there && !still) { g.globalAlpha = 0.3; Robots.draw(g, id, x - bot.dx * 7, y - lift, mood, t, bot.dx); g.globalAlpha = 1; }
  Robots.draw(g, id, x, y - lift, mood, t, bot.dx);

  const top = y - lift - Robots.look(id).height;
  if (resting) for (let i = 0; i < 2; i++) {
    const age = still ? 0.3 + i * 0.4 : (t * 0.45 + i * 0.5) % 1, zx = x + 8 + Math.round(age * 6), zy = Math.round(top + 5 - age * 11), s = 2 + i;
    g.globalAlpha = still ? 1 : 1 - age * 0.8;
    box(g, "#E6F1F0", zx, zy, s + 1, 1); box(g, "#E6F1F0", zx, zy + s, s + 1, 1);
    for (let k = 1; k < s; k++) box(g, "#E6F1F0", zx + s - k, zy + k, 1, 1);
    g.globalAlpha = 1;
  }
  if (off && there) { // a pulled plug
    box(g, "#FF8A72", x + 8, top - 1, 4, 4); box(g, "#FF8A72", x + 9, top - 3, 1, 2); box(g, "#FF8A72", x + 11, top - 3, 1, 2); box(g, "#FF8A72", x + 9, top + 3, 1, 3);
  }
}

// Two small floating hands on the keyboard, in front of the desk.
function drawHands(id, bot, t) {
  if (ais.get(id).state !== "working" || bot.path.length) return;
  const [x, y] = deskOf(id), look = Robots.look(id);
  [-6, 4].forEach((dx, i) => {
    const hit = calm.matches ? 0 : Math.sin(t * 17 + i * 2.6) > 0 ? 1 : 0;
    box(g, "#0A1A20", x + dx - 1, y - 16 + hit, 5, 5); box(g, look.paint.a, x + dx, y - 15 + hit, 3, 3);
  });
}

function drawAll(t) {
  g.drawImage(back, camX, camY);
  drawSky(t);
  drawParol(t);
  const things = [
    [58, () => drawJukebox(...JUKEBOX, t)], [57, () => drawPlant(10, 62)], [57, () => drawPlant(258, 60)],
    [80, () => drawSofa(263, 84)], [118, () => drawBag(236, 118, "#A34A66")], [118, () => drawBag(290, 118, "#3FA7A0")],
    [121, () => drawTable(263, 118, t)], [150, () => drawSofa(263, 154)], [195, () => drawPlant(204, 197)],
  ];
  for (const id of ais.keys()) {
    const [x, y] = deskOf(id), bot = bots.get(id);
    things.push([y - 5, () => { drawDesk(x, y, id, t); drawHands(id, bot, t); }], [bot.y, () => drawBot(id, bot, t)]);
  }
  things.sort((m, n) => m[0] - n[0]).forEach(([, draw]) => draw());
  for (const [id, bot] of bots) {
    const px = (bot.x - camX) * zoom / ratio, py = (bot.y + 3 - camY) * zoom / ratio;
    const w = bot.tag.offsetWidth, max = stage.clientWidth;
    bot.tag.style.transform = `translate(${Math.round(Math.min(Math.max(px - w / 2, 4), max - w - 4))}px, ${Math.round(py)}px)`;
    bot.tag.style.zIndex = Math.round(bot.y);
  }
}

// ================================================================ the assistant talks
const face = $("face").getContext("2d");
let line = "", shown = 0, waiting = null, talkUntil = 0, lineSince = 0;
let voiced = false, talking = false, listening = false;      // this line is said out loud; she speaks right now
let holding = false;            // an answer stays until the next question; news about robots does not replace it

function say(text) {
  if (holding || talking) return;
  if (shown < line.length || performance.now() - lineSince < 1800) waiting = text;   // only the newest waits
  else begin(text);
}

// Whatever was being said is over, because something new starts.
function quiet() {
  holding = false; shown = line.length; lineSince = -1e9;
}

function begin(text, by = "", voice = false) {
  voiced = voice;
  $("by").textContent = by && `(${by} answered)`;
  line = text; shown = calm.matches ? text.length : 0; waiting = null; lineSince = performance.now();
  $("said").textContent = text;
  $("typed").textContent = text.slice(0, shown);
}

function talk(dt, t) {
  if (shown < line.length) {
    const before = Math.floor(shown);
    shown = Math.min(line.length, shown + dt * Math.max(34, line.length / 8));      // long answers do not take forever
    if (!voiced) for (let i = before; i < Math.floor(shown); i++) if (i % 2 === 0 && /[\p{L}\p{N}]/u.test(line[i])) Sound.letter(line[i]);
    $("typed").textContent = line.slice(0, Math.floor(shown));
    $("typed").scrollTop = $("typed").scrollHeight;
    if (!voiced) talkUntil = t + 0.15;
    lineSince = performance.now();
  } else if (waiting && performance.now() - lineSince > 1800) begin(waiting);
  face.clearRect(0, 0, 38, 36);
  const resting = [...ais.values()].every(a => a.state === "cooldown" || a.state === "off") && ais.size > 0;
  Robots.draw(face, "assistant", 19, 34 + (calm.matches ? 0 : Math.round(Math.sin(t * 2) * 1.2)), t < talkUntil ? "talk" : resting ? "sleep" : "idle", t,
    calm.matches ? 0 : Math.round(Math.sin(t * 0.5) * 1.2));
}

// "at 4:05 PM", "tomorrow at 8:00 AM" or "on Dec 27 at 8:00 AM"
function at(ms) {
  const when = new Date(ms), midnight = new Date();
  midnight.setHours(24, 0, 0, 0);
  const day = ms < midnight ? "" : ms < midnight.setDate(midnight.getDate() + 1) ? "tomorrow " : `on ${when.toLocaleDateString("en", { month: "short", day: "numeric" })} `;
  return `${day}at ${when.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}`;
}

function announce(old, ai) {
  if (old.state === ai.state && old.manual === ai.manual) return;
  const all = [...ais.values()], up = all.filter(a => a.state === "idle" || a.state === "working");
  if (ai.state === "working") say(`${ai.name} takes the job. ${ai.task.length > 70 ? ai.task.slice(0, 67) + "..." : ai.task}`);
  else if (!up.length) {
    const first = all.filter(a => a.state === "cooldown" && !a.manual && a.until).sort((m, n) => m.until - n.until)[0];
    say(first ? `Everyone is resting. ${first.name} is back first, ${at(first.until)}.` : "Nobody is free. Wake someone from their break, or add a key.");
  } else if (ai.state === "cooldown") say(ai.manual ? `${ai.name} is on a break.` : `${ai.name} rests until ${at(ai.until).replace(/^at /, "")}. ${ai.why || "It hit its limit"}.`);
  else if (ai.state === "off") say(`${ai.name} is off. ${ai.why}.`);
  else say(`${ai.name} is ${old.state === "working" ? "done" : old.state === "off" ? "ready" : "back"}.`);
}

const EFFECT = { working: "start", cooldown: "tired", off: "off" };

// ================================================================ the list on the right
function left(until) {
  const s = Math.max(0, Math.ceil((until - Date.now()) / 1000)), two = n => String(n).padStart(2, "0");
  return s >= 3600 ? `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
}

function make(tag, className, text) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text) e.textContent = text;
  return e;
}

function addRow(id) {
  const li = make("li"), row = make("button", "row"), portrait = make("canvas"), words = make("span"), name = make("span"), state = make("span", "state"), count = make("span", "count");
  row.type = "button"; portrait.width = portrait.height = 26; portrait.setAttribute("aria-hidden", "true");
  words.append(name, state); row.append(portrait, words, count);
  const more = make("div", "more"), why = make("p"), bar = make("div", "bar"), fill = make("i"), used = make("p"), doing = make("div", "do");
  const task = make("button", "", "Give a task"), rest = make("button", "", "Rest"), limit = make("button", "wide", "Test limit");
  task.type = rest.type = limit.type = "button";
  limit.title = "Pretends that this AI hit its limit. The next one takes a small job.";
  bar.append(fill); doing.append(task, rest, limit); more.append(why, bar, used, doing); li.append(row, more);
  row.onclick = () => pick(id);
  task.onclick = () => { Sound.effect("click"); bridge?.ask("task", id); };
  rest.onclick = () => {
    const state = ais.get(id).state;
    Sound.effect("click");
    if (state === "off") bridge?.open_settings(id); else bridge?.ask(state === "cooldown" ? "wake" : "rest", id);
  };
  limit.onclick = () => { Sound.effect("click"); quiet(); bridge?.ask("limit", id); };
  $("list").append(li);
  Object.assign(bots.get(id), { li, row, portrait: portrait.getContext("2d"), name, state, count, more, why, bar, fill, used, task, rest, limit });
}

function drawRow(id) {
  const ai = ais.get(id), bot = bots.get(id), open = picked === id, limited = ai.limit > 0;
  const text = { idle: "Free", working: ai.task || "Working", cooldown: ai.manual ? "On a break" : ai.until ? `Resting ${left(ai.until)}` : "Resting", off: ai.why.replace(" in Settings", "") || "Off" }[ai.state];
  const put = (e, value) => { if (e.textContent !== value) e.textContent = value; };
  bot.li.className = ai.state + (open ? " picked" : "");
  bot.row.setAttribute("aria-expanded", open);
  bot.more.hidden = !open;
  put(bot.name, ai.name); put(bot.state, text); put(bot.count, limited && !ai.until ? `${ai.used}/${ai.limit}` : "");     // the countdown needs the room
  put(bot.why, { idle: "Free and ready for a job.", working: ai.task || "Working on a job.", off: `${ai.why || "Off"}.`,
    cooldown: ai.manual ? "On a break until you wake it." : `${ai.why || "Resting"}. ${ai.until ? `Back ${at(ai.until)}.` : ""}` }[ai.state]);
  bot.bar.hidden = !limited;
  if (limited) { const part = Math.min(1, ai.used / ai.limit); bot.fill.style.width = part * 100 + "%"; bot.fill.hidden = !part; bot.bar.classList.toggle("full", part >= 0.8); }
  put(bot.used, limited ? `${ai.used} of ${ai.limit} requests today` : `${ai.used || "No"} request${ai.used === 1 ? "" : "s"} today`);
  bot.task.disabled = ai.state !== "idle";
  bot.limit.disabled = ai.state !== "idle" || $("question").disabled;
  bot.rest.disabled = ai.state === "cooldown" && !ai.manual;
  put(bot.rest, ai.state === "cooldown" && ai.manual ? "Wake up" : ai.state === "working" ? "Rest after" : ai.state === "off" ? (ai.why.includes("key") ? "Add key" : "Set up") : "Rest");
  bot.rest.className = ai.state === "off" ? "main" : "";
  bot.tag.className = (ai.state === "off" ? "off" : "") + (open ? " picked" : "");
}

function pick(id) {
  if (settingsOpen) bridge?.open_settings(id);
  const same = picked === id;
  if (same && settingsOpen) return;
  picked = same ? null : id;
  for (const other of ais.keys()) drawRow(other);
  if (same) return;
  const bot = bots.get(id), ai = ais.get(id);
  bot.li.scrollIntoView({ block: "nearest" });
  if (ai.state === "off") Sound.effect("click");
  else { bot.happy = performance.now() / 1000 + 1.2; Sound.hello(Robots.look(id).voice); }
}

// ================================================================ from Python
const BLANK = { state: "off", task: "", until: 0, why: "", used: 0, limit: null, manual: false };

function setAis(rows) {
  ais.clear(); bots.clear(); $("list").replaceChildren(); $("tags").replaceChildren();
  for (const row of rows) ais.set(row.id, { ...BLANK, name: row.id, ...row });
  const t = performance.now() / 1000;
  [...ais.keys()].forEach((id, i) => {
    const ai = ais.get(id), tag = make("span", "", ai.name);
    $("tags").append(tag);
    const [x, y] = ai.state === "idle" ? FREE[i % FREE.length] : ai.state === "cooldown" ? SOFAS[i % SOFAS.length] : seatAt(id);
    bots.set(id, { x, y, goal: [x, y], path: [], speed: 34, dx: 0, phase: i * 1.9, happy: 0, nextWalk: t + 2 + i, tag });
    addRow(id);
  });
  if (!ais.has(picked)) picked = ais.keys().next().value ?? null;
  for (const id of ais.keys()) drawRow(id);
  $("empty").hidden = ais.size > 0;
  const up = [...ais.values()].filter(a => a.state === "idle" || a.state === "working").length;
  begin(`Hi, I'm ${assistant}. ` + (up ? `${up} of your ${ais.size} AIs ${up === 1 ? "is" : "are"} ready. Ask me something.` : "None of your AIs is ready yet. Pick one on the right and press Add key."));
}

function updateAi(change) {
  const old = ais.get(change.id);
  if (!old) return;
  const ai = { ...old, ...change };
  ais.set(change.id, ai);
  if (ai.state !== old.state) {
    place(change.id, performance.now() / 1000);
    Sound.effect(EFFECT[ai.state] || (old.state === "working" ? "done" : "wake"));
  }
  announce(old, ai);
  drawRow(change.id);
}

// ================================================================ pointer, sound buttons, the loop
function under(event) {
  const area = stage.getBoundingClientRect();
  const x = (event.clientX - area.left) * ratio / zoom + camX, y = (event.clientY - area.top) * ratio / zoom + camY;
  const hits = [...bots].filter(([, bot]) => Math.abs(x - bot.x) < 14 && y > bot.y - 30 && y < bot.y + 9).sort((m, n) => n[1].y - m[1].y);
  if (hits.length) return hits[0][0];
  return Math.abs(x - JUKEBOX[0]) < 12 && y > JUKEBOX[1] - 36 && y < JUKEBOX[1] + 2 ? JUKEBOX : null;
}
stage.addEventListener("pointermove", e => stage.classList.toggle("over", under(e) !== null));
stage.addEventListener("pointerdown", e => {
  const hit = under(e);
  if (hit === JUKEBOX) Sound.toggleMusic(); else if (hit !== null && hit !== picked) pick(hit);
  else if (hit !== null) { bots.get(hit).happy = performance.now() / 1000 + 1.2; if (ais.get(hit).state !== "off") Sound.hello(Robots.look(hit).voice); }
});

// ================================================================ the question box
let target = "", asked = "", settingsOpen = false;

function aim(id) {
  target = ais.has(id) ? id : "";
  $("to").hidden = !target;
  $("to").textContent = target && `To ${ais.get(target).name} x`;
  $("question").placeholder = `Ask ${target ? ais.get(target).name : assistant} something`;
}
$("to").onclick = () => { aim(""); $("question").focus(); };
$("ask").onsubmit = e => {
  e.preventDefault();
  if ($("question").disabled) { bridge?.stop(); return; }
  const text = $("question").value.trim();
  if (!text) { $("question").focus(); return; }
  quiet();
  asked = text;
  bridge?.send_question(text, target);
};
addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if (settingsOpen) bridge?.close_settings(); else if ($("question").disabled || talking) bridge?.stop();
});

function setAsking(on) {
  $("question").disabled = on;
  $("send").textContent = on ? "Stop" : "Ask";
  if (!on) $("question").focus(); else if ($("question").value.trim() === asked) $("question").value = "";     // a test leaves it alone
  for (const id of ais.keys()) drawRow(id);
}

// Her real voice, from Python. The music makes room for it.
function setTalking(on) {
  talking = on;
  $("hush").hidden = !on;
  Sound.duck(on || listening);
  if (!on) talkUntil = 0;
}
$("hush").onclick = () => bridge?.stop();
function setListening(on) { listening = on; Sound.duck(on || talking); }     // so she hears you, not the music

function hear({ text, by, voice }) {
  // Without an answer the question goes back in the box, ready to try again.
  if (by) aim(""); else if (!$("question").value) $("question").value = asked;
  asked = "";
  holding = Boolean(by);
  begin(text, by, voice);
}

// Settings lies over the room. The list stays, and picks the AI to set up.
$("settings").onclick = () => {
  Sound.effect("click");
  if (settingsOpen) { bridge?.close_settings(); return; }
  if (!picked && ais.size) pick(ais.keys().next().value);
  if (picked) bridge?.open_settings(picked);
};

function setSettings(open) {
  settingsOpen = open;
  $("settings").textContent = open ? "Close" : "Settings";
}
$("music").onclick = () => { Sound.toggleMusic(); Sound.effect("click"); };
$("effects").onclick = () => { Sound.toggleEffects(); Sound.effect("click"); };
$("next").onclick = () => { Sound.effect("click"); Sound.nextTune(); };
$("volume").oninput = e => Sound.setVolume(e.target.value / 100);
$("volume").onchange = () => Sound.effect("click");

let saving = 0;
Sound.onChange(prefs => {
  $("music").textContent = prefs.music ? "Music on" : "Music off";
  $("music").setAttribute("aria-pressed", prefs.music);
  $("effects").textContent = prefs.effects ? "Sounds on" : "Sounds off";
  $("effects").setAttribute("aria-pressed", prefs.effects);
  $("volume").value = Math.round(prefs.volume * 100);
  $("tune").textContent = `♪ ${Sound.names[prefs.tune]}`;
  clearTimeout(saving);
  saving = setTimeout(() => bridge?.save_sound(JSON.stringify(prefs)), 400);
});

let last = 0;
function frame(now) {
  requestAnimationFrame(frame);
  // 30 pictures a second is plenty for pixels, and easy on the battery.
  if (!awake || now - last < 31) return;
  const dt = Math.min(0.1, (now - last) / 1000), t = now / 1000;
  last = now;
  for (const [id, bot] of bots) move(id, bot, dt, t);
  drawAll(t);
  talk(dt, t);
  for (const [id, bot] of bots) {
    bot.portrait.clearRect(0, 0, 26, 26);
    const state = ais.get(id).state;
    Robots.draw(bot.portrait, id, 13, 25, state === "off" ? "off" : t < bot.happy ? "happy" : state === "cooldown" ? "sleep" : state === "working" ? "work" : "idle", calm.matches ? 1 : t);
  }
}
setInterval(() => { if (awake) for (const [id, ai] of ais) if (ai.state === "cooldown") drawRow(id); }, 500);

function setAwake(on) { awake = on; Sound.setAwake(on); }

function start(hello) {
  assistant = hello.name || assistant;
  $("who").textContent = assistant;
  aim("");
  new ResizeObserver(fit).observe(stage);
  fit();
  Sound.begin(hello.sound || {});
  requestAnimationFrame(frame);
}

if (window.qt?.webChannelTransport) new QWebChannel(qt.webChannelTransport, channel => {
  bridge = channel.objects.bridge;
  bridge.ais_set.connect(text => setAis(JSON.parse(text)));
  bridge.ai_updated.connect(text => updateAi(JSON.parse(text)));
  bridge.awake_changed.connect(setAwake);
  bridge.news.connect(text => begin(text));
  bridge.words.connect(text => hear(JSON.parse(text)));
  bridge.asking.connect(setAsking);
  bridge.talking.connect(setTalking);
  bridge.listening.connect(setListening);
  bridge.word.connect(() => { if (!calm.matches) talkUntil = performance.now() / 1000 + 0.2; });      // the mouth moves with each word
  bridge.settings_open.connect(setSettings);
  bridge.open_question.connect(id => { aim(id); $("question").focus(); });
  bridge.hello(text => { start(JSON.parse(text)); bridge.ready(); });
});
else { start({}); setAis([]); }    // opened in a normal browser: an empty office, nothing pretended
