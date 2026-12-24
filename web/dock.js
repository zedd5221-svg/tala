/* The dock at the bottom of the screen. It shows the scene that Python sends:
   sleeping, listening (you type), first (the first screenshot, before it is sent),
   looking (an AI works on it) or speaking (the answer).
   Guide: start (you pick a window), watching and tip. These make no sound. */
"use strict";

const $ = id => document.getElementById(id);
const SCENES = ["sleeping", "listening", "first", "looking", "speaking", "start", "watching", "tip"];
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const face = $("face").getContext("2d"), robot = $("robot").getContext("2d");
let bridge = null, scene = { state: "sleeping" }, assistant = "", line = "", shown = 0, talkUntil = 0, last = 0, talking = false, hearing = "", loud = [];

const put = (e, text) => { if (e.textContent !== text) e.textContent = text; };

function show(next) {
  const before = scene.state;
  scene = next;
  const { state } = scene;
  $("dock").className = state;
  for (const name of SCENES) $(name).hidden = name !== state;

  // The picture is only in this page while you look at it.
  if (state === "first") $("picture").src = scene.picture; else $("picture").removeAttribute("src");

  if (state === "first") {
    $("firstwatch").hidden = !scene.guide;
    put($("firstnote"), scene.guide ? "I would like to check your work. This picture of the window goes to an AI. I only show it this first time."
      : "This picture of your screen goes to an AI with your question. I only show it this first time.");
    $("without").hidden = Boolean(scene.guide);
    put($("no"), scene.guide ? "Don't send" : "Cancel");
  }
  if (state === "start") start();
  for (const e of document.querySelectorAll(".watch span")) put(e, scene.title || "");
  if (state === "watching") { put($("status"), scene.status || "All quiet."); $("check").disabled = scene.busy || scene.paused; }
  if (state === "tip") {
    put($("kind"), scene.where ? `${scene.kind}, ${scene.where}` : scene.kind);
    put($("hint"), scene.hint);
    put($("fix"), scene.fix); $("fix").hidden = !scene.fix;
    $("more").hidden = !scene.more;
  }

  if (state === "listening") {
    put($("note"), scene.note || `With a picture of this screen. In front: ${scene.title}`);
    $("note").className = scene.note ? "not" : "";
    $("question").value = scene.question || "";
    $("question").placeholder = scene.called ? "Or click here to type" : `Ask ${assistant} something`;
    if (!scene.called) { $("question").focus(); $("question").select(); }       // called by voice, the keyboard is elsewhere
    hears(scene.hears);
  } else $("question").value = "";
  if (state === "first") $("first").focus();
  if (state === "looking") { put($("who"), scene.text); put($("asked"), scene.question); }

  line = state === "speaking" ? scene.text : "";
  shown = calm.matches ? line.length : 0;
  put($("said"), line); put($("typed"), line.slice(0, shown));
  $("hush").hidden = !scene.voice; $("hush").disabled = !talking;
  put($("close"), scene.guiding ? "Back to watching" : "Close");
  put($("by"), scene.by ? `${assistant} (${scene.by} answered)` : assistant);

  sound(state, before);
  draw(performance.now() / 1000);
}

// What the microphone is doing: "hearing" your question, "writing" it down, "off" (you can start it), or nothing.
function hears(what) {
  hearing = what;
  loud = [];
  $("mic").hidden = !what;
  $("talk").hidden = what !== "off";
  $("meter").hidden = what !== "hearing" || calm.matches;
  put($("hearing"), { hearing: "I'm listening. Just talk.", writing: "Writing it down...", off: "Type it, or say it." }[what] || "");
  meter();
}

function meter() {
  const g = $("meter").getContext("2d");
  g.clearRect(0, 0, 32, 12);
  for (let i = 0; i < 8; i++) {
    const high = 1 + Math.round(11 * (loud[loud.length - 8 + i] || 0));
    g.fillStyle = high > 2 ? "#FFB454" : "#3B7480";
    g.fillRect(i * 4, 12 - high, 3, high);
  }
}

function typeInstead() {
  if (scene.called) { scene.called = false; $("question").placeholder = `Ask ${assistant} something`; }
  bridge?.type_it();
}

function start() {
  $("windows").replaceChildren(...scene.windows.map((w, i) => {
    const label = document.createElement("label"), input = document.createElement("input"), name = document.createElement("span");
    label.className = "pick"; name.textContent = label.title = w.title;
    Object.assign(input, { type: "radio", name: "window", value: w.id, checked: i === 0 });
    label.append(input, name);
    return label;
  }));
  if (!scene.windows.length) $("windows").textContent = "I found no window that I may watch.";
  $("begin").disabled = !scene.windows.length;
  $("goal").value = scene.goal;
  document.querySelector(`[name=mode][value=${scene.mode}]`).checked = true;
  $("minutes").value = scene.minutes;
  $("cap").value = scene.cap;
  $("aloud").checked = scene.aloud;
  $("goal").focus();
}

// Only when the office is closed. Otherwise the office makes the sounds.
function sound(state, before) {
  const { sound } = scene;
  if (sound) { Sound.prefs.effects = sound.effects; Sound.setVolume(sound.volume); }
  Sound.setAwake(Boolean(sound));
  if (sound && state !== before) setTimeout(() => Sound.effect({ sleeping: "click", listening: "wake", looking: "start", speaking: "done" }[state] || "click"), 60);
}

function draw(t) {
  const { state } = scene, still = calm.matches || state === "sleeping";
  face.clearRect(0, 0, 38, 36);
  Robots.draw(face, "assistant", 19, 34 + (still ? 0 : Math.round(Math.sin(t * 2) * 1.2)), state === "sleeping" || scene.paused ? "sleep" : state === "watching" ? "watch" : t < talkUntil ? "talk" : "idle", t);
  if (state === "looking" && scene.id) { robot.clearRect(0, 0, 26, 26); Robots.draw(robot, scene.id, 13, 25, "work", calm.matches ? 1 : t); }
}

function frame(now) {
  requestAnimationFrame(frame);
  if (scene.state === "sleeping" || now - last < (scene.state === "watching" ? 125 : 31)) return;       // asleep, nothing moves
  const dt = Math.min(0.1, (now - last) / 1000), t = now / 1000;
  last = now;
  if (shown < line.length) {
    const before = Math.floor(shown);
    shown = Math.min(line.length, shown + dt * Math.max(34, line.length / 8));
    if (!scene.voice) for (let i = before; i < Math.floor(shown); i++) if (i % 2 === 0 && /[\p{L}\p{N}]/u.test(line[i])) Sound.letter(line[i]);
    put($("typed"), line.slice(0, Math.floor(shown)));
    $("typed").scrollTop = $("typed").scrollHeight;
    if (!scene.voice) talkUntil = t + 0.15;
  }
  draw(t);
}

$("sleeping").onclick = $("again").onclick = () => bridge?.wake();
$("question").onpointerdown = () => { if (scene.called) typeInstead(); };
$("question").oninput = () => { if (hearing === "hearing" || hearing === "writing") typeInstead(); };
$("talk").onclick = () => bridge?.say_it();
$("cancel").onclick = $("close").onclick = $("leave").onclick = () => bridge?.close();
$("no").onclick = () => scene.guide ? bridge?.guide("skip", "") : bridge?.close();
$("yes").onclick = () => scene.guide ? bridge?.guide("send", "") : bridge?.first("picture");
for (const [id, what] of [["check", "check"], ["end", "stop"], ["more", "show"], ["got", "got"], ["bad", "bad"]]) $(id).onclick = () => bridge?.guide(what, "");
$("start").onsubmit = e => {
  e.preventDefault();
  const window = document.querySelector("[name=window]:checked")?.value;
  if (window) bridge?.guide("start", JSON.stringify({ window, goal: $("goal").value, mode: document.querySelector("[name=mode]:checked").value, minutes: Math.round($("minutes").value), cap: Math.round($("cap").value), aloud: $("aloud").checked }));
};
$("without").onclick = () => bridge?.first("words");
$("stop").onclick = $("hush").onclick = () => bridge?.stop();
$("listening").onsubmit = e => { e.preventDefault(); const text = $("question").value.trim(); if (text) bridge?.send(text); };
addEventListener("keydown", e => { if (e.key === "Escape") bridge?.close(); });

if (window.qt?.webChannelTransport) new QWebChannel(qt.webChannelTransport, channel => {
  bridge = channel.objects.bridge;
  bridge.scene.connect(text => show(JSON.parse(text)));
  bridge.talking.connect(on => { talking = on; $("hush").disabled = !on; if (!on) talkUntil = 0; });
  bridge.word.connect(() => { if (!calm.matches) talkUntil = performance.now() / 1000 + 0.2; });      // the mouth moves with each word
  bridge.can_hear.connect(phrase => put($("how"), phrase ? `Say "${phrase}"` : "Ctrl+Shift+Space"));
  bridge.hears.connect(what => { if (scene.state === "listening") hears(what); });
  bridge.level.connect(level => { if (hearing === "hearing") { loud = [...loud.slice(-7), level]; meter(); } });
  new ResizeObserver(() => bridge.fit($("dock").offsetWidth, $("dock").offsetHeight)).observe($("dock"));
  bridge.hello(name => {
    assistant = name;
    put($("name"), name);
    Sound.begin({ music: false });
    requestAnimationFrame(frame);
    bridge.ready();
  });
});
