/* Retro sound: three looping tunes, effects and robot voices, all made live with Web Audio.
   No audio files. Everything goes through one volume. */
"use strict";

const Sound = (() => {
  const prefs = { music: true, effects: true, volume: 0.5, tune: 0 };
  let ac = null, master, musicBus, effectsBus, noise;
  const pulses = {};
  let timer = 0, step = 0, nextAt = 0, awake = true;
  const listeners = [];

  // ---------------------------------------------------------------- tunes
  // Lead notes are NAME/LENGTH in sixteenths, "-" is a rest, one string per bar (16 in total).
  const TUNES = [
    {
      name: "Morning Shift", bpm: 116, duty: 0.25, arp: [0, 1, 2, 1], arpEvery: 2, plan: "AABA",
      kick: "x.....x.x.......", snare: "....x.......x..x", hat: "x.x.x.x.x.x.x.x.", bass: "0..0..7.0..0.7..",
      A: {
        chords: "C Am F G C Em F G",
        lead: ["E5/3 G5/3 E5/2 C5/4 -/4", "A4/3 C5/3 E5/2 D5/4 C5/4", "F5/3 E5/3 D5/2 C5/4 A4/4", "B4/3 D5/3 G5/2 F5/4 D5/4",
          "E5/3 G5/3 C6/2 B5/4 G5/4", "G5/3 E5/3 B4/2 E5/6 -/2", "A5/2 G5/2 F5/2 E5/2 D5/2 E5/2 F5/4", "G5/6 D5/2 B4/4 -/4"],
      },
      B: {
        chords: "Am Em F C Dm G C G",
        lead: ["C5/4 E5/4 A5/6 G5/2", "G5/4 E5/4 B4/8", "A4/2 C5/2 F5/4 E5/4 C5/4", "E5/6 D5/2 C5/4 -/4",
          "D5/3 F5/3 A5/2 G5/4 F5/4", "G5/3 F5/3 D5/2 B4/4 D5/4", "E5/2 G5/2 C6/4 G5/4 E5/4", "D5/4 F5/4 G5/2 -/6"],
      },
    },
    {
      name: "Coffee Break", bpm: 82, duty: 0.5, arp: [0, 2, 1, 3], arpEvery: 2, plan: "ABAB",
      kick: "x.........x.....", snare: "....x.......x...", hat: "..x...x...x...x.", bass: "0.....0.7.....4.",
      A: {
        chords: "Fmaj7 Em7 Dm7 Cmaj7 Fmaj7 Em7 Dm7 G7",
        lead: ["A4/4 C5/2 E5/6 C5/4", "B4/4 D5/2 G5/6 -/4", "A4/4 C5/2 F5/4 E5/2 C5/4", "E5/8 -/2 G4/2 B4/4",
          "A4/2 C5/2 E5/4 A5/4 G5/4", "G5/6 E5/2 D5/4 B4/4", "C5/4 D5/4 F5/2 E5/2 D5/4", "D5/6 B4/2 G4/4 -/4"],
      },
      B: {
        chords: "Am7 Dm7 G7 Cmaj7 Am7 Dm7 Fmaj7 G7",
        lead: ["E5/6 C5/2 A4/4 C5/4", "D5/6 C5/2 A4/8", "B4/4 D5/4 F5/6 E5/2", "E5/4 G5/4 B4/4 -/4",
          "E5/2 G5/2 A5/4 G5/4 E5/4", "F5/4 E5/2 D5/2 A4/8", "A4/4 C5/4 E5/6 C5/2", "D5/8 -/8"],
      },
    },
    {
      name: "Night Desk", bpm: 98, duty: 0.125, arp: [0, 1, 2, 3, 2, 1], arpEvery: 1, plan: "AABB",
      kick: "x...x...x...x...", snare: "....x.......x...", hat: "..x...x...x...xx", bass: "0.0.0.0.0.0.7.7.",
      A: {
        chords: "Am F C G Am F Dm E",
        lead: ["A4/2 E5/4 D5/2 C5/4 B4/4", "A4/6 C5/2 F4/4 A4/4", "G4/2 E5/4 D5/2 C5/4 G4/4", "B4/6 D5/2 G4/4 B4/4",
          "A4/2 E5/4 D5/2 E5/4 G5/4", "A5/6 G5/2 F5/4 C5/4", "D5/4 F5/2 E5/2 D5/4 A4/4", "G#4/4 B4/4 E5/6 -/2"],
      },
      B: {
        chords: "F G Am Em F C Dm E",
        lead: ["C5/6 A4/2 C5/4 F5/4", "D5/6 B4/2 D5/4 G5/4", "E5/4 C5/2 E5/2 A5/4 G5/4", "G5/6 E5/2 B4/8",
          "A4/2 C5/2 F5/4 E5/4 C5/4", "E5/6 D5/2 C5/4 G4/4", "F5/4 E5/2 D5/2 C5/2 B4/2 A4/4", "B4/4 G#4/4 E4/4 -/4"],
      },
    },
  ];

  const SEMITONE = { C: 0, "C#": 1, D: 2, "D#": 3, E: 4, F: 5, "F#": 6, G: 7, "G#": 8, A: 9, "A#": 10, B: 11 };
  const CHORD = { "": [0, 4, 7, 12], m: [0, 3, 7, 12], 7: [0, 4, 7, 10], maj7: [0, 4, 7, 11], m7: [0, 3, 7, 10] };
  const hz = midi => 440 * Math.pow(2, (midi - 69) / 12);

  function noteToMidi(note) {
    const [, name, octave] = /^([A-G]#?)(\d)$/.exec(note);
    return SEMITONE[name] + 12 * (Number(octave) + 1);
  }

  // Turns a tune into one list of steps: [{lead, chord}], sixteen for each bar.
  function compile(tune) {
    const out = [];
    for (const part of tune.plan) {
      const chords = tune[part].chords.split(" ");
      chords.forEach((text, bar) => {
        const [, root, kind] = /^([A-G]#?)(.*)$/.exec(text);
        const steps = Array.from({ length: 16 }, () => ({ root: SEMITONE[root], chord: CHORD[kind], lead: null }));
        let at = 0;
        for (const token of tune[part].lead[bar].split(" ")) {
          const [note, length] = token.split("/");
          if (note !== "-") steps[at].lead = { midi: noteToMidi(note), length: Number(length) };
          at += Number(length);
        }
        if (at !== 16) throw new Error(`${tune.name} ${part} bar ${bar + 1} has ${at} steps, not 16`);
        out.push(...steps);
      });
    }
    return out;
  }
  const SONGS = TUNES.map(compile);

  // ---------------------------------------------------------------- the sound chip
  function open() {
    if (ac) return;
    ac = new AudioContext();
    const soft = ac.createBiquadFilter();
    soft.type = "lowpass";
    soft.frequency.value = 7000;
    master = ac.createGain();
    master.connect(soft).connect(ac.destination);
    musicBus = ac.createGain();
    effectsBus = ac.createGain();
    musicBus.connect(master);
    effectsBus.connect(master);

    // Noise that holds each value for a few samples sounds like an old console.
    noise = ac.createBuffer(1, ac.sampleRate / 2, ac.sampleRate);
    const data = noise.getChannelData(0);
    for (let i = 0, value = 0; i < data.length; i++) {
      if (i % 5 === 0) value = Math.random() < 0.5 ? -1 : 1;
      data[i] = value;
    }
    applyVolume(0);
  }

  function pulse(duty) {
    if (!pulses[duty]) {
      const n = 40, real = new Float32Array(n), imag = new Float32Array(n);
      for (let k = 1; k < n; k++) {
        real[k] = 2 / (k * Math.PI) * Math.sin(2 * Math.PI * k * duty);
        imag[k] = 2 / (k * Math.PI) * (1 - Math.cos(2 * Math.PI * k * duty));
      }
      pulses[duty] = ac.createPeriodicWave(real, imag);
    }
    return pulses[duty];
  }

  // wave: a pulse width (0.125, 0.25, 0.5) or "triangle"
  function tone(bus, wave, from, at, length, gain, to) {
    const osc = ac.createOscillator(), env = ac.createGain();
    if (wave === "triangle") osc.type = "triangle"; else osc.setPeriodicWave(pulse(wave));
    osc.frequency.setValueAtTime(from, at);
    if (to) osc.frequency.exponentialRampToValueAtTime(to, at + length);
    env.gain.setValueAtTime(0, at);
    env.gain.linearRampToValueAtTime(gain, at + 0.004);
    env.gain.linearRampToValueAtTime(gain * 0.6, at + length * 0.5);
    env.gain.linearRampToValueAtTime(0, at + length);
    osc.connect(env).connect(bus);
    osc.start(at);
    osc.stop(at + length + 0.01);
  }

  function hiss(bus, at, length, gain, lowest) {
    const source = ac.createBufferSource(), filter = ac.createBiquadFilter(), env = ac.createGain();
    source.buffer = noise;
    filter.type = "highpass";
    filter.frequency.value = lowest;
    env.gain.setValueAtTime(gain, at);
    env.gain.exponentialRampToValueAtTime(0.0001, at + length);
    source.connect(filter).connect(env).connect(bus);
    source.start(at, Math.random() * 0.2);
    source.stop(at + length);
  }

  // ---------------------------------------------------------------- music
  function playStep(at) {
    const tune = TUNES[prefs.tune], song = SONGS[prefs.tune], now = song[step % song.length], beat = step % 16;
    const sixteenth = 15 / tune.bpm;
    if (now.lead) tone(musicBus, tune.duty, hz(now.lead.midi), at, now.lead.length * sixteenth * 0.92, 0.15);
    if (beat % tune.arpEvery === 0) {
      const pick = tune.arp[(beat / tune.arpEvery) % tune.arp.length];
      tone(musicBus, 0.125, hz(60 + now.root + now.chord[pick]), at, sixteenth * tune.arpEvery * 0.8, 0.045);
    }
    const bass = tune.bass[beat];
    if (bass !== ".") tone(musicBus, "triangle", hz(36 + now.root + Number(bass)), at, sixteenth * 1.9, 0.34);
    if (tune.kick[beat] === "x") tone(musicBus, "triangle", 150, at, 0.11, 0.42, 42);
    if (tune.snare[beat] === "x") hiss(musicBus, at, 0.12, 0.13, 1400);
    if (tune.hat[beat] === "x") hiss(musicBus, at, 0.035, 0.05, 6000);
  }

  function schedule() {
    if (ac.state !== "running") return;
    // After a long pause, carry on from now instead of rushing through the missed steps.
    if (nextAt < ac.currentTime) nextAt = ac.currentTime + 0.05;
    while (nextAt < ac.currentTime + 0.25) {
      playStep(nextAt);
      nextAt += 15 / TUNES[prefs.tune].bpm;
      step++;
    }
  }

  let low = false;        // the music is soft while the assistant speaks

  function applyVolume(seconds = 0.08) {
    if (!ac) return;
    const at = ac.currentTime;
    master.gain.setTargetAtTime(prefs.volume, at, seconds / 3 + 0.001);
    musicBus.gain.setTargetAtTime(prefs.music ? (low ? 0.12 : 0.55) : 0, at, seconds / 3 + 0.001);
    effectsBus.gain.setTargetAtTime(prefs.effects ? 0.8 : 0, at, 0.001);
  }

  function run() {
    if (!ac) return;
    clearInterval(timer);
    timer = 0;
    if (!awake) { ac.suspend(); return; }
    ac.resume();
    if (prefs.music) timer = setInterval(schedule, 60);
  }

  // ---------------------------------------------------------------- effects
  const EFFECTS = {
    click: t => tone(effectsBus, 0.25, 660, t, 0.045, 0.12),
    start: t => [523, 659, 784].forEach((f, i) => tone(effectsBus, 0.25, f, t + i * 0.055, 0.07, 0.14)),
    done: t => { tone(effectsBus, 0.5, 988, t, 0.07, 0.12); tone(effectsBus, 0.5, 1319, t + 0.07, 0.24, 0.12); },
    tired: t => [440, 349, 262].forEach((f, i) => tone(effectsBus, 0.5, f, t + i * 0.13, 0.15, 0.13, f * 0.94)),
    wake: t => tone(effectsBus, 0.25, 330, t, 0.2, 0.13, 990),
    off: t => { tone(effectsBus, "triangle", 520, t, 0.4, 0.3, 50); hiss(effectsBus, t + 0.3, 0.1, 0.05, 3000); },
  };
  let lastEffect = 0;

  function effect(name) {
    if (!ac || !prefs.effects || ac.state !== "running") return;
    // Two at once would only be noise.
    if (ac.currentTime - lastEffect < 0.09) return;
    lastEffect = ac.currentTime;
    EFFECTS[name](ac.currentTime + 0.005);
  }

  // Each robot answers a click with its own three beeps.
  function hello(voice) {
    if (!ac || !prefs.effects || ac.state !== "running") return;
    voice.steps.forEach((s, i) => tone(effectsBus, voice.wave, voice.hz * Math.pow(2, s / 12),
      ac.currentTime + 0.01 + i * 0.075, 0.07, voice.wave === "triangle" ? 0.34 : 0.13));
  }

  // One tiny beep for a letter while the assistant talks. The letter picks the pitch.
  const SCALE = [0, 2, 4, 7, 9];
  function letter(char) {
    if (!ac || !prefs.effects || ac.state !== "running") return;
    const note = 74 + SCALE[char.toLowerCase().charCodeAt(0) % SCALE.length];
    tone(effectsBus, 0.5, hz(note), ac.currentTime + 0.002, 0.04, 0.055);
  }

  // ---------------------------------------------------------------- outside
  function changed() {
    listeners.forEach(f => f({ ...prefs }));
  }

  return {
    names: TUNES.map(t => t.name),
    prefs,
    begin(saved) {
      if (typeof saved.music === "boolean") prefs.music = saved.music;
      if (typeof saved.effects === "boolean") prefs.effects = saved.effects;
      if (saved.volume >= 0 && saved.volume <= 1) prefs.volume = saved.volume;
      if (Number.isInteger(saved.tune) && TUNES[saved.tune]) prefs.tune = saved.tune;
      open();
      run();
      // A normal browser stays silent until the first click. The app window does not.
      addEventListener("pointerdown", () => { if (awake && ac.state !== "running") ac.resume(); });
      changed();
    },
    onChange(f) { listeners.push(f); },
    playing: () => Boolean(ac) && ac.state === "running" && prefs.music && prefs.volume > 0,
    // Which beat we are on, so the jukebox can dance.
    beat: () => Math.floor(step / 4),
    toggleMusic() { prefs.music = !prefs.music; applyVolume(); run(); changed(); },
    toggleEffects() { prefs.effects = !prefs.effects; applyVolume(); changed(); },
    setVolume(v) { prefs.volume = v; applyVolume(); changed(); },
    nextTune() { prefs.tune = (prefs.tune + 1) % TUNES.length; step = 0; if (!prefs.music) this.toggleMusic(); else changed(); },
    setAwake(on) { awake = on; run(); },
    duck(on) { low = on; applyVolume(0.4); },
    effect, hello, letter,
  };
})();
