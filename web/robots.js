/* The floating heads. Each AI has its own shape, colours, eyes and voice.
   An AI that is not listed here gets a head invented from its id, so no two look the same. */
"use strict";

const Robots = (() => {
  /* `half` is the left half, eleven dots wide; the right half is its mirror.
     Letters are colours from `paint`, "." is empty, "v" is the dark face screen.
     The outline, the light from the top left and the shade at the bottom right are added by build(). */
  const LOOKS = {
    // Twins: two colours, two sparkling antennas, one star eye and one round eye.
    gemini: {
      paint: { a: "#5B8DEF", b: "#A46BE8", c: "#FFE9A8", d: "#33457F", v: "#141B3A" }, mirror: { a: "b" },
      glow: "#CFE0FF", desk: "stars", voice: { hz: 523, wave: 0.25, steps: [0, 7, 12] },
      half: ["...c.......", "..ccc......", "...c.......", "...d.......", "...d..aaaaa", "....aaaaaaa", "...aaaaaaaa", "..aaaaaaaaa",
        "..aavvvvvvv", ".aaavvvvvvv", "daavvvvvvvv", "daavvvvvvvv", "daavvvvvvvv", "daavvvvvvvv", ".aaavvvvvvv", "..aavvvvvvv",
        "..aaaaaaaaa", "...aaaaaaaa", "....aaaaaaa", "......ddddd"],
      face(p, mood, t, dx) {
        if (mood === "idle" || mood === "work") {
          p(6 + dx, 9, 2, 6); p(4 + dx, 11, 6, 2);
          eye(p, 13, 10, 4, 4, mood, t, dx);
        } else { eye(p, 5, 10, 4, 4, mood, t, dx); eye(p, 13, 10, 4, 4, mood, t, dx); }
      },
    },
    // Fast: a racing helmet with fins, a stripe and one light that runs across the visor.
    groq: {
      paint: { a: "#F2603C", b: "#C23A22", c: "#FFF1DC", d: "#6E1F16", v: "#26110F" },
      glow: "#FFC44D", desk: "trophy", voice: { hz: 784, wave: 0.125, steps: [0, 5, 12] },
      half: ["...........", "..........c", ".........cc", ".......aacc", ".....aaaacc", "b..aaaaaacc", "bbaaaaaaacc", "bbaaaaaaaaa",
        "bbaaaaaaaaa", "bbaavvvvvvv", "bbavvvvvvvv", "bbavvvvvvvv", "bbavvvvvvvv", ".baavvvvvvv", "..aaaaaaaaa", "..aaaddddda",
        "...aaaaaaaa", "....aaddddd", "......aaaaa"],
      face(p, mood, t) {
        if (mood === "sleep" || mood === "off") { p(6, 12, 10, 1); return; }
        if (mood === "happy") { eye(p, 5, 10, 4, 3, mood, t, 0); eye(p, 13, 10, 4, 3, mood, t, 0); return; }
        const run = Math.floor(t * (mood === "work" ? 22 : 8)) % 20, at = run < 10 ? run : 20 - run;
        p(5, 11, 12, 1); p(4 + at, 10, 4, 3);
      },
    },
    // A switchboard: a square box, two antennas and a row of lights.
    openrouter: {
      paint: { a: "#DDE4EA", b: "#5A6B7B", c: "#6EE7B7", d: "#7E8F9E", v: "#10242A" },
      glow: "#6EE7B7", desk: "cables", voice: { hz: 440, wave: 0.5, steps: [0, 0, 7] },
      half: ["cc.........", "cc.........", ".d.........", ".d.........", "..d........", "..aaaaaaaaa", ".aaaaaaaaaa", ".aabbbbbbbb",
        ".aaaaaaaaaa", "daavvvvvvvv", "daavvvvvvvv", "daavvvvvvvv", "daavvvvvvvv", "daavvvvvvvv", "daavvvvvvvv", ".aaaaaaaaaa",
        ".aaaababaab", ".aaaaaaaaaa", "..aaaaaaaaa", "...dd......"],
      face(p, mood, t, dx) {
        eye(p, 5, 10, 3, 4, mood, t, dx); eye(p, 14, 10, 3, 4, mood, t, dx);
        if (mood !== "off" && mood !== "sleep") {
          const speed = mood === "work" ? 9 : 2;
          ["#6EE7B7", "#FFB454", "#F2603C", "#6EE7B7", "#5B8DEF", "#FFB454"].forEach((c, i) => {
            if (Math.sin(t * speed + i * 2.1) > -0.2) p(4 + i * 2 + (i > 2 ? 2 : 0), 7, 1, 1, c);
          });
        }
      },
    },
    // Wind: warm stripes like a sunset, hair blown to one side, tall narrow eyes.
    mistral: {
      paint: { a: "#FFD84D", b: "#FFB02E", c: "#FF8A24", e: "#F4652A", f: "#D9432B", v: "#2A1210" },
      glow: "#FFE27A", desk: "fan", voice: { hz: 587, wave: "triangle", steps: [0, 4, 9] },
      half: ["...........", "...........", "...........", "......aaaaa", "....aaaaaaa", "...aaaaaaaa", "..aaaaaaaaa", "..bbbbbbbbb",
        ".bbbbbbbbbb", ".bbvvvvvvvv", ".ccvvvvvvvv", ".ccvvvvvvvv", ".ccvvvvvvvv", ".eevvvvvvvv", "..eeeeeeeee", "..eeeeeeeee",
        "...ffffffff", "....fffffff", "......fffff"],
      over: ["......aaaaaaaaa.......", "...aaaaaaaaaaaaaaaa...", ".....aaaaaaaa...aaaaa."],
      face(p, mood, t, dx) { eye(p, 6, 9, 2, 5, mood, t, dx, 4); eye(p, 14, 9, 2, 5, mood, t, dx, 4); },
    },
    // A deep-sea diver: a round brass window and one big eye behind it.
    deepseek: {
      paint: { a: "#3D6BFF", c: "#E2B04A", d: "#2445B8", v: "#0A1B4D" },
      glow: "#9FE8FF", desk: "fish", voice: { hz: 220, wave: "triangle", steps: [0, -3, -7] },
      half: [".........cc", ".........cc", "........ccc", "......aaaaa", "....aaaaaaa", "...aaaaaccc", "..aaaaccccc", "..aaaccvvvv",
        ".aaaccvvvvv", "caaacvvvvvv", "ccaacvvvvvv", "ccaacvvvvvv", "caaacvvvvvv", ".aaaccvvvvv", "..aaaccvvvv", "..aaaaccccc",
        "...aaaaaccc", "..ddddddddd", ".cddcddcddc", "..ddddddddd"],
      face(p, mood, t, dx) {
        if (mood !== "idle" && mood !== "work") { eye(p, 8, 9, 6, 4, mood, t, 0); return; }
        if (blinking(t, 1.7)) { p(8, 11, 6, 1); return; }
        p(9, 8, 4, 6); p(8, 9, 6, 4);
        const roll = mood === "work" ? Math.round(Math.sin(t * 5)) : dx;
        p(10 + roll, 10, 2, 2, "#0A1B4D");
      },
    },
    // A llama with headphones. It lives on this computer.
    ollama: {
      paint: { a: "#F3E9D7", b: "#E3CDB0", c: "#3FA7A0", d: "#4A3A34" }, ink: "#33261F",
      glow: "#BFF3E6", desk: "cactus", voice: { hz: 330, wave: 0.25, steps: [0, 3, 0] },
      half: ["..aa.......", "..aaa......", "..aba......", "..aba..aaaa", "..aaa.aaaaa", "...aaaaaaaa", "..aaaaaaaaa", ".caaaaaaaaa",
        "ccaaaaaaaaa", "ccaaaaaaaaa", "ccaaaaaaaaa", "ccaaaabbbbb", ".caaabbbbbb", "..aaabbbbdd", "..aaabbbbbd", "..aaaabbbbb",
        "...aaaaaaaa", "..aaaaaaaaa", "...aa.aaa.a"],
      face(p, mood, t, dx) { eye(p, 5, 7, 3, 4, mood, t, dx); eye(p, 14, 7, 3, 4, mood, t, dx); if (mood === "idle") { p(5 + dx, 7, 1, 1, "#FFF"); p(14 + dx, 7, 1, 1, "#FFF"); } },
    },
    // Not built yet: a cardboard box with tape, two holes and a question mark.
    custom: {
      paint: { a: "#C99A62", b: "#A87B48", c: "#E9DDBF", v: "#2B1D12" },
      glow: "#FFF3D0", desk: "tools", voice: { hz: 392, wave: 0.5, steps: [0, 4, 6] },
      half: ["...........", "bb.........", ".bbb.......", "..aaaaaaaaa", ".aaaaaaaacc", ".aaaaaaaacc", ".aaaaaaaacc", ".aaaaaaaaaa",
        ".avvvvvvaaa", ".avvvvvvaaa", ".avvvvvvaaa", ".avvvvvvaaa", ".avvvvvvaaa", ".aaaaaaaaaa", ".aaaaaaaaaa", ".abbbbbbbbb",
        ".aaaaaaaaaa", ".aaaaaaaaaa", ".aaaaaaaaaa"],
      face(p, mood, t, dx) {
        eye(p, 3, 9, 4, 3, mood, t, dx); eye(p, 16, 9, 2, 2, mood, t, dx);
        p(15, 3, 3, 1, "#7A4E22"); p(17, 4, 1, 1, "#7A4E22"); p(16, 5, 1, 1, "#7A4E22"); p(16, 7, 1, 1, "#7A4E22");
      },
    },
    // The assistant. "Tala" is a bright star, so she carries one with eight points.
    assistant: {
      paint: { a: "#E6F1F0", b: "#5E8A93", c: "#FFB454", v: "#0F2A33" },
      glow: "#FFB454", voice: { hz: 659, wave: 0.5, steps: [0, 4, 7] },
      half: ["..............", "..............", "..............", "..............", "..............", "..............", "..............",
        "..............", "..............", ".............c", "........aaaaaa", "......aaaaaaaa", ".....aaaaaaaaa", "....aaaaaaaaaa",
        "...aaaaaaaaaaa", "...aaavvvvvvvv", "..aaavvvvvvvvv", ".caaavvvvvvvvv", "ccaaavvvvvvvvv", "ccaaavvvvvvvvv", "ccaaavvvvvvvvv",
        "ccaaavvvvvvvvv", ".caaavvvvvvvvv", "..aaavvvvvvvvv", "...aaavvvvvvvv", "...aaaaaaaaaaa", "....aaaaaaaaaa", "......aaaaaaaa",
        ".........bbbbb"],
      face(p, mood, t, dx) {
        // A line when she sleeps, half open when she watches, open when she is with you.
        const star = STAR[mood] || STAR.open;
        for (const [x, y, w, h] of star) p(x - 1, y - 1, w + 2, h + 2, "#0A1A20");
        for (const [x, y, w, h] of star) p(x, y, w, h, "#FFB454");
        eye(p, 8, 17, 3, 4, mood, t, dx); eye(p, 17, 17, 3, 4, mood, t, dx);
        if (mood === "talk") {
          // The mouth is a sound wave.
          for (let i = 0; i < 6; i++) { const h = 1 + Math.round(1.4 * Math.abs(Math.sin(t * 11 + i * 1.7))); p(11 + i, 22 - (h >> 1), 1, h); }
        } else p(12, 22, 4, 1);
      },
    },
  };

  const STAR = {
    open: [[13, 0, 2, 10], [8, 5, 12, 1], [12, 4, 4, 3], [11, 3, 1, 1], [16, 3, 1, 1], [10, 2, 1, 1], [17, 2, 1, 1], [11, 7, 1, 1], [16, 7, 1, 1], [10, 8, 1, 1], [17, 8, 1, 1]],
    watch: [[13, 3, 2, 7], [8, 5, 12, 1], [12, 4, 4, 3]],
    sleep: [[8, 5, 12, 1], [13, 6, 2, 4]],
  };

  const blinking = (t, seed) => (t + seed * 1.37) % (3.1 + seed % 1.3) < 0.13;

  // One eye in a box of w x h dots.
  function eye(p, x, y, w, h, mood, t, dx, seed = 0) {
    const middle = y + (h >> 1);
    if (w < 3 && (mood === "sleep" || mood === "happy")) { x--; w += 2; }      // room for a curve
    if (mood === "off") p(x, middle, w, 1);
    else if (mood === "sleep") { p(x, y + h - 2, 1, 1); p(x + w - 1, y + h - 2, 1, 1); p(x + 1, y + h - 1, w - 2, 1); }
    else if (mood === "happy") { p(x, y + 1, 1, 2); p(x + w - 1, y + 1, 1, 2); p(x + 1, y, w - 2, 1); }
    else if (blinking(t, seed)) p(x, middle, w, 1);
    else if (mood === "work") p(x + Math.round(Math.sin(t * 6)), y + 1, w, Math.max(2, h - 2));
    else p(x + dx, y, w, h);
  }

  // ---------------------------------------------------------------- heads for AIs we do not know
  function hash(text) {
    let h = 2166136261;
    for (const c of text) h = Math.imul(h ^ c.codePointAt(0), 16777619);
    return (h ^ h >>> 13) >>> 0;
  }

  const SHAPES = {
    round: [5, 3, 2, 1, 1, 0, 0, 0, 0, 1, 1, 2, 3, 5],
    square: [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    bell: [6, 5, 4, 3, 2, 2, 1, 1, 1, 0, 0, 0, 0, 0],
    gem: [6, 5, 4, 3, 2, 1, 0, 0, 1, 2, 3, 4, 5, 6],
  };
  const TOPS = {
    aerial: ["..........c", "..........c", "..........d", "..........d"],
    horns: ["b..........", "bb.........", ".bb........", "..bb......."],
    bulb: ["........ccc", ".......cccc", ".......cccc", "........ddd"],
    crest: ["..........c", "........ccc", "......ccccc", ".....cccccc"],
    ears: ["...........", "..bb.......", ".bbbb......", ".bbbb......"],
  };

  function invent(id) {
    const h = hash(id), shapes = Object.values(SHAPES), tops = Object.values(TOPS);
    const hue = h % 24 * 15, shape = shapes[(h >>> 5) % shapes.length], top = tops[(h >>> 9) % tops.length], style = (h >>> 13) % 3;
    const half = [...top];
    shape.forEach((inset, row) => {
      let line = ".".repeat(inset) + "a".repeat(11 - inset);
      if (row >= 5 && row <= 9) { const edge = Math.max(inset + 2, 3); line = line.slice(0, edge) + "v".repeat(11 - edge); }
      if (row === 11) line = line.slice(0, 7) + "bbbb";
      half.push(line);
    });
    return {
      paint: { a: hsl(hue, 62, 60), b: hsl(hue + 30, 50, 42), c: hsl(hue + 180, 80, 70), d: hsl(hue, 30, 32), v: hsl(hue, 45, 12) },
      glow: hsl(hue + 180, 90, 80), desk: ["cactus", "stars", "trophy"][style],
      voice: { hz: 260 + h % 12 * 45, wave: [0.125, 0.25, 0.5][style], steps: [[0, 4, 7], [0, 7, 3], [7, 4, 0]][style] },
      half,
      face(p, mood, t, dx) {
        const [w, tall] = [[3, 3], [2, 4], [4, 2]][style];
        eye(p, 5, 9, w, tall, mood, t, dx); eye(p, 17 - w, 9, w, tall, mood, t, dx);
      },
    };
  }

  // ---------------------------------------------------------------- drawing
  function hsl(h, s, l) {
    h = (h % 360 + 360) % 360; s /= 100; l /= 100;
    const f = n => { const k = (n + h / 30) % 12; return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1)))); };
    return "#" + [f(0), f(8), f(4)].map(v => v.toString(16).padStart(2, "0")).join("");
  }
  const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const mix = (a, b, k) => { const x = rgb(a), y = rgb(b); return `rgb(${x.map((v, i) => Math.round(v + (y[i] - v) * k)).join()})`; };

  function build(look) {
    const width = look.half[0].length * 2, rows = look.half.map(line => {
      if (line.length * 2 !== width) throw new Error(`A row is ${line.length} dots wide: ${line}`);
      return [...line, ...[...line].reverse().map(c => look.mirror?.[c] ?? c)];
    });
    (look.over || []).forEach((line, y) => [...line].forEach((c, x) => { if (c !== ".") rows[y][x] = c; }));
    const at = (x, y) => rows[y]?.[x] ?? ".";
    const paint = off => {
      const canvas = document.createElement("canvas");
      canvas.width = width + 2; canvas.height = rows.length + 2;
      const g = canvas.getContext("2d");
      for (let y = -1; y <= rows.length; y++) for (let x = -1; x <= width; x++) {
        const c = at(x, y);
        if (c === ".") {
          if (at(x - 1, y) !== "." || at(x + 1, y) !== "." || at(x, y - 1) !== "." || at(x, y + 1) !== ".") g.fillStyle = "#0A1A20";
          else continue;
        } else {
          const colour = look.paint[c];
          let light = 0;
          if (c !== "v") {
            if (at(x, y + 1) === "." || at(x + 1, y) === ".") light = -0.28;
            else if (at(x, y - 1) === "." || at(x - 1, y) === ".") light = 0.38;
          }
          let out = light < 0 ? mix(colour, "#0A1A20", -light) : mix(colour, "#FFFFFF", light);
          if (off) { const [r, g2, b] = out.match(/\d+/g).map(Number), grey = Math.round((r * 3 + g2 * 5 + b * 2) / 10 * 0.5); out = `rgb(${grey + 14},${grey + 24},${grey + 30})`; }
          g.fillStyle = out;
        }
        g.fillRect(x + 1, y + 1, 1, 1);
      }
      return canvas;
    };
    return { ...look, on: paint(false), dark: paint(true), width: width + 2, height: rows.length + 2 };
  }

  const ready = {};
  function look(id) {
    if (!Object.hasOwn(ready, id)) ready[id] = build(Object.hasOwn(LOOKS, id) ? LOOKS[id] : invent(id));
    return ready[id];
  }

  /* Draws a head with its bottom centre at (x, y).
     mood: idle, work, sleep, off, happy, talk.   dx: where it looks, -1 to 1. */
  function draw(g, id, x, y, mood, t, dx = 0) {
    const l = look(id), left = Math.round(x - l.width / 2), top = Math.round(y - l.height), off = mood === "off";
    g.drawImage(off ? l.dark : l.on, left, top);
    l.face((px, py, w, h, colour) => {
      g.fillStyle = off ? "#4C616A" : colour || l.ink || l.glow;
      g.fillRect(left + 1 + px, top + 1 + py, w, h);
    }, mood, t, dx);
  }

  return { look, draw };
})();
