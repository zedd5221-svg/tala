/* Settings. The page shows what Python sends and asks Python to change things.
   It never sees an API key: the key field lies on top of this page and belongs to Python. */
"use strict";

const $ = id => document.getElementById(id);
const rows = new Map(), lists = new Map();      // lists: ai id -> {models, why} or "loading"
let bridge = null, picked = null, showing = false, placed = "", page = "ai", voice = null, ears = null, starting = null;

const put = (e, text) => { if (e.textContent !== text) e.textContent = text; };
const MOOD = { idle: "idle", working: "work", cooldown: "sleep", off: "off" };

function head(canvas, row) {
  const g = canvas.getContext("2d");
  g.clearRect(0, 0, canvas.width, canvas.height);
  Robots.draw(g, row.id, 13, 25, MOOD[row.state], 1);
}

const stateText = row => ({ idle: "Ready", working: "Working", cooldown: row.manual ? "On a break" : "Resting", off: row.why.replace(" in Settings", "") })[row.state];

function drawDetail(fresh = false) {
  const row = rows.get(picked);
  $("detail").hidden = !row || page !== "ai";
  if (!row) return;
  const busy = row.state === "working", ready = row.base_url && (row.has_key || !row.needs_key);
  head($("head"), row);
  put($("name"), row.name); put($("note"), row.note); put($("state"), stateText(row));
  $("state").className = row.state;

  $("address").hidden = !row.own_address;
  if (fresh) { $("url").value = row.base_url; put($("urlnote"), ""); }
  $("saveurl").disabled = busy;

  $("keyline").hidden = !row.needs_key && !row.has_key;
  $("savekey").disabled = busy;
  if (fresh) { put($("keywrong"), ""); show(false); }
  put($("keynote"), row.has_key ? "A key is saved, in Windows Credential Manager only." : row.needs_key ? "It will be saved in Windows Credential Manager only."
    : row.own_address ? "No key needed for an address on this PC or your network." : "No key needed. Install it, start it, and get a model there.");
  $("getkey").hidden = !row.key_page; put($("getkey"), row.needs_key ? "Get a key (website)" : "Get it (website)");
  $("forget").hidden = !row.has_key;
  $("forget").disabled = busy;

  if (fresh) $("model").value = row.model;
  $("load").disabled = !ready || lists.get(row.id) === "loading";
  $("usemodel").disabled = busy;
  drawModels();

  $("test").disabled = busy || !ready || !row.model || row.state === "cooldown";
  put($("tested"), row.tested || (row.sees === null ? "One small picture of a word shows if the model works." : row.sees ? "Works. It can see pictures." : "Works, with text only."));
  drawTurns(row);
  placeKey();
}

// Its place in your order, for each kind of job.
const KINDS = { ask: "Ask", coding: "Coding", writing: "Writing" }, turns = {};
for (const [kind, label] of Object.entries(KINDS)) {
  const li = document.createElement("li"), name = document.createElement("span"), place = document.createElement("span");
  const [earlier, later] = [["Earlier", -1], ["Later", 1]].map(([text, step]) => {
    const button = document.createElement("button");
    button.type = "button"; button.textContent = text; button.setAttribute("aria-label", `${label}: ${text.toLowerCase()}`);
    button.onclick = () => bridge.move(picked, kind, step);
    return button;
  });
  name.textContent = label; place.setAttribute("role", "status");
  li.append(name, place, earlier, later);
  $("turns").append(li);
  turns[kind] = { place, earlier, later };
}

function drawTurns(row) {
  for (const [kind, { place, earlier, later }] of Object.entries(turns)) {
    const turn = row.turns[kind];
    put(place, `${turn} of ${row.of}`);
    earlier.disabled = turn === 1; later.disabled = turn === row.of;
  }
}

// Tells Python where the key field belongs right now.
function placeKey() {
  if (!bridge || !rows.has(picked)) return;
  const slot = $("keyslot").getBoundingClientRect(), view = $("detail").getBoundingClientRect();
  const visible = slot.width > 0 && slot.top >= view.top && slot.bottom <= view.bottom;
  const place = [picked, Math.round(slot.left), Math.round(slot.top), Math.round(slot.width), Math.round(slot.height), visible];
  const text = place.join() + rows.get(picked).has_key;
  if (text === placed) return;
  placed = text;
  bridge.place_key(...place);
}

function show(on) {
  showing = on;
  $("showkey").textContent = on ? "Hide" : "Show";
  $("showkey").setAttribute("aria-pressed", on);
  bridge?.show_key(on);
}

function saveKey() {
  if ($("savekey").disabled) return;
  const id = picked;
  lists.delete(id);
  bridge.save_key(id, problem => {
    if (picked !== id) return;
    put($("keywrong"), problem);
    if (problem) bridge.focus_key(); else { show(false); lists.set(id, "loading"); drawDetail(); }
  });
}

function drawModels() {
  const row = rows.get(picked), list = lists.get(picked), note = $("modelnote");
  note.className = "";
  let shown = [];
  if (list === "loading") put(note, "Loading the list...");
  else if (list?.why) { note.className = "wrong"; put(note, list.why); }
  else if (!list) put(note, row.model ? `In use: ${row.model}` : "Load the list, then choose one.");
  else {
    // The name in use is in the box, so it must not hide the other models.
    const typed = $("model").value.trim().toLowerCase(), search = typed === row.model.toLowerCase() ? "" : typed;
    shown = list.models.filter(m => m.id.toLowerCase().includes(search));
    const free = list.models.filter(m => m.free).length;
    put(note, !list.models.length ? "The list is empty." : !shown.length ? "Not in the list. Press Use this to try it anyway."
      : `${shown.length} models${free ? `, ${free} free` : ""}${shown.length > 150 ? ". Type to search." : "."}`);
    shown = shown.slice(0, 150).map(m => ({ ...m, tag: free ? (m.free ? "free" : "paid") : "" }));
  }
  $("models").replaceChildren(...shown.map(m => {
    const li = document.createElement("li"), button = document.createElement("button"), name = document.createElement("span"), tag = document.createElement("span");
    name.textContent = m.id; tag.textContent = m.tag; tag.className = m.tag; button.type = "button";
    button.setAttribute("aria-pressed", m.id === row.model);
    button.append(name, tag);
    button.onclick = () => { if (rows.get(picked).state !== "working") { $("model").value = m.id; bridge.set_model(picked, m.id); } };
    li.append(button);
    return li;
  }));
}

function choose(id) {
  if (!rows.has(id)) return;
  picked = id;
  turnTo("ai");
  const row = rows.get(id);
  if (!lists.has(id) && row.base_url && (row.has_key || !row.needs_key)) load();
  drawDetail(true);
  if (row.needs_key && !row.has_key && row.base_url) bridge.focus_key();
}

function load() {
  lists.set(picked, "loading");
  bridge.load_models(picked);
}

// Four pages: the AI that you picked, the assistant's voice, her ears, and how she starts.
function turnTo(next) {
  if (page === "mic" && next !== "mic") bridge.practice(false);
  page = next;
  $("start").hidden = page !== "start";
  $("tostart").setAttribute("aria-pressed", page === "start");
  $("mic").hidden = page !== "mic";
  $("tomic").setAttribute("aria-pressed", page === "mic");
  $("voice").hidden = page !== "voice";
  $("tovoice").setAttribute("aria-pressed", page === "voice");
  drawDetail();
  placeKey();
}

function drawVoice() {
  const g = $("mouth").getContext("2d");
  g.clearRect(0, 0, 38, 36);
  Robots.draw(g, "assistant", 19, 34, voice.talking ? "talk" : "idle", 1);
  put($("voicename"), `${voice.assistant}'s voice`);
  $("answers").checked = voice.answers;
  if ($("voices").childElementCount !== voice.voices.length) $("voices").replaceChildren(...voice.voices.map(v => {
    const label = document.createElement("label"), input = document.createElement("input"), name = document.createElement("span");
    label.className = "pick"; name.textContent = `${v.name} (${[v.language, v.gender.toLowerCase()].filter(Boolean).join(", ")})`;
    Object.assign(input, { type: "radio", name: "voice", value: v.id });
    input.onchange = () => change({ voice: v.id });
    label.append(input, name);
    return label;
  }));
  for (const input of document.querySelectorAll("[name=voice]")) input.checked = input.value === voice.voice;
  $("english").hidden = !voice.voices.length || voice.voices.some(v => /^(fil|tl)/i.test(v.language));
  [$("speed").min, $("speed").max] = voice.speeds;
  $("speed").value = voice.speed; $("loud").value = voice.volume;
  put($("try"), voice.talking ? "Stop" : "Hear it");
  put($("voicewrong"), voice.problem);
}

function drawEars() {
  const g = $("ear").getContext("2d"), { on, ready, practice, count } = ears;
  g.clearRect(0, 0, 38, 36);
  Robots.draw(g, "assistant", 19, 34, on ? "idle" : "sleep", 1);
  put($("micname"), `${ears.assistant}'s ears`);
  put($("onlabel"), `Listen for "${ears.phrase}"`);
  $("on").checked = on;
  $("micstate").className = ears.problem ? "wrong" : "quiet";
  put($("micstate"), ears.problem || (!on ? "The microphone is off." : ready ? "She is listening." : "Starting..."));
  $("getfiles").hidden = !ears.missing;
  $("practice").disabled = !ready;
  put($("practice"), practice ? "Done" : "Practice");
  put($("count"), practice ? `Say "${ears.phrase}" from your seat. Heard: ${count}` : "Count how often she hears you. Nothing is sent.");
  $("level").hidden = !practice;
  if (!practice) drawLevel(0);
  $("sensitivity").value = ears.sensitivity;
  const names = ["", ...ears.microphones];
  if (ears.microphone && !names.includes(ears.microphone)) names.push(ears.microphone);
  if ($("mics").dataset.names !== names.join("|")) {
    $("mics").dataset.names = names.join("|");
    $("mics").replaceChildren(...names.map(id => {
      const label = document.createElement("label"), input = document.createElement("input"), name = document.createElement("span");
      label.className = "pick"; name.textContent = id || "The one that Windows uses";
      Object.assign(input, { type: "radio", name: "microphone", value: id });
      input.onchange = () => changeEars({ microphone: id });
      label.append(input, name);
      return label;
    }));
  }
  for (const kind of ["microphone", "languages", "size"]) for (const input of document.querySelectorAll(`[name=${kind}]`)) input.checked = input.value === ears[kind];
}

function drawLevel(level) {
  const g = $("level").getContext("2d");
  for (let i = 0; i < 15; i++) { g.fillStyle = i < Math.round(level * 15) ? "#FFB454" : "#1B3F4B"; g.fillRect(i * 4, 0, 3, 8); }
}

function drawStart() {
  const { files, possible, on, assistant } = starting, g = $("hello").getContext("2d");
  g.clearRect(0, 0, 38, 36);
  Robots.draw(g, "assistant", 19, 34, "idle", 1);
  put($("startname"), `Starting ${assistant}`);
  put($("files"), files.busy ? `Downloading: ${files.done} of ${files.total} MB` : files.here ? "All here. She can hear you without internet."
    : `To hear you, she needs ${files.total} MB of speech files, once. They come from GitHub and Hugging Face.`);
  $("get").hidden = files.busy || files.here;
  $("stopget").hidden = $("progress").hidden = !files.busy;
  put($("fileswrong"), files.problem);
  if (files.busy) {
    const p = $("progress").getContext("2d"), full = Math.floor(40 * files.done / files.total);
    for (let i = 0; i < 40; i++) { p.fillStyle = i < full ? "#FFB454" : "#1B3F4B"; p.fillRect(i * 4, 0, 3, 8); }
    $("progress").setAttribute("aria-valuemax", files.total);
    $("progress").setAttribute("aria-valuenow", files.done);
  }
  put($("windowslabel"), `Start ${assistant} when Windows starts`);
  $("windows").checked = on;
  $("windows").disabled = !possible;
  put($("windowsnote"), possible ? "She starts quietly: only the bar at the bottom, without the office." : "This works in the finished app. build.py makes it.");
}

$("tostart").onclick = () => turnTo(page === "start" ? "ai" : "start");
$("getfiles").onclick = () => { turnTo("start"); bridge.get_files(); };
$("get").onclick = () => bridge.get_files();
$("stopget").onclick = () => bridge.stop_files();
$("windows").onchange = e => bridge.start_with_windows(e.target.checked);

const changeEars = what => bridge.change_ears(JSON.stringify(what));
$("tomic").onclick = () => turnTo(page === "mic" ? "ai" : "mic");
$("on").onchange = e => changeEars({ on: e.target.checked });
$("practice").onclick = () => bridge.practice(!ears.practice);
$("sensitivity").onchange = e => changeEars({ sensitivity: Number(e.target.value) });
for (const input of document.querySelectorAll("[name=languages], [name=size]")) input.onchange = () => changeEars({ [input.name]: input.value });

const change = what => bridge.change_voice(JSON.stringify(what));
$("tovoice").onclick = () => turnTo(page === "voice" ? "ai" : "voice");
$("answers").onchange = e => change({ answers: e.target.checked });
$("speed").onchange = e => change({ speed: Number(e.target.value) });
$("loud").onchange = e => change({ volume: Number(e.target.value) });
$("try").onclick = () => voice.talking ? bridge.stop_voice() : bridge.try_voice();

$("close").onclick = () => bridge.close();
$("savekey").onclick = saveKey;
$("showkey").onclick = () => { show(!showing); bridge.focus_key(); };
$("keyslot").onfocus = () => bridge.focus_key();
$("detail").onscroll = placeKey;
// Anything that grows or shrinks can move the key field, for example an error above it.
const moved = new ResizeObserver(placeKey);
for (const part of [$("detail"), $("keyslot"), ...$("detail").children]) moved.observe(part);
addEventListener("keydown", e => { if (e.key === "Escape") bridge?.close(); });

// Tab goes through the key field as if it were part of the page.
function leaveKey(forward) {
  const stops = [...document.querySelectorAll("button, input, #keyslot")].filter(e => !e.disabled && e.offsetParent);
  stops[stops.indexOf($("keyslot")) + (forward ? 1 : -1)]?.focus();
}
$("forget").onclick = () => { lists.delete(picked); bridge.forget_key(picked); };
$("getkey").onclick = () => bridge.key_page(picked);
$("load").onclick = () => { load(); drawDetail(); };
$("test").onclick = () => bridge.test(picked);
$("model").oninput = drawModels;
$("modelpart").onsubmit = e => { e.preventDefault(); const name = $("model").value.trim(); if (name) bridge.set_model(picked, name); };
$("address").onsubmit = e => {
  e.preventDefault();
  const id = picked;
  lists.delete(id);
  bridge.set_address(id, $("url").value, problem => {
    if (picked !== id) return;
    if (!problem) drawDetail(true);
    put($("urlnote"), problem);
  });
};

if (window.qt?.webChannelTransport) new QWebChannel(qt.webChannelTransport, channel => {
  bridge = channel.objects.bridge;
  bridge.rows_set.connect(text => {
    rows.clear();
    for (const row of JSON.parse(text)) rows.set(row.id, row);
    choose(rows.has(picked) ? picked : rows.keys().next().value);
  });
  bridge.row_set.connect(text => { const row = JSON.parse(text); rows.set(row.id, row); if (row.id === picked) drawDetail(); });
  bridge.models_set.connect(text => { const { id, models, why } = JSON.parse(text); lists.set(id, { models, why }); if (id === picked) drawDetail(); });
  bridge.chosen.connect(choose);
  bridge.voice_set.connect(text => { voice = JSON.parse(text); drawVoice(); });
  bridge.ears_set.connect(text => { ears = JSON.parse(text); drawEars(); });
  bridge.start_set.connect(text => { starting = JSON.parse(text); drawStart(); });
  bridge.page_set.connect(turnTo);
  bridge.level.connect(level => { if (ears?.practice) drawLevel(level); });
  bridge.key_entered.connect(saveKey);
  bridge.key_left.connect(leaveKey);
  bridge.ready();
});
