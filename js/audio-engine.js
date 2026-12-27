/* Castle Warrior — Adaptive WebAudio Music & Foley Engine
 * Zero-dependency procedural soundtrack (5 seasonal stages × 4 intensity layers)
 * plus layered combat/UI foley. Exposed as window.CastleAudio.
 */
(function (root) {
  'use strict';

  var AC = null;
  try {
    AC = root.AudioContext || root.webkitAudioContext || null;
  } catch (_) {
    AC = null;
  }

  var ctx = null;
  var masterGain = null;
  var compressor = null;
  var musicGain = null;
  var sfxGain = null;
  var reverbNode = null;
  var reverbSend = null;
  var sfxReverbSend = null;
  var noiseWhite = null;
  var noisePink = null;

  // Dynamic layer buses (smooth crossfades via setTargetAtTime)
  var layerGains = {
    calm: null,
    combat: null,
    boss: null,
    overdrive: null
  };

  // Engine state
  var state = {
    stage: 0,
    inCombat: false,
    inBoss: false,
    inOverdrive: false,
    paused: false,
    titleScreen: false
  };

  var musicEnabled = true;
  var musicVolume = 0.42;
  var masterMuted = false;
  var unlocked = false;

  // Scheduler state (rock-solid lookahead clock)
  var schedulerTimer = null;
  var LOOKAHEAD_MS = 25;
  var SCHEDULE_AHEAD_SEC = 0.14;
  var nextNoteTime = 0;
  var currentStep = 0;
  var currentBar = 0;
  var lastStageScheduled = 0;
  var stageFadeUntil = 0;
  var lastSfxAt = Object.create(null);

  // Subtle stereo pan availability
  var canPan = false;

  function clamp(v, lo, hi) {
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function midiToHz(midi) {
    return 440 * Math.pow(2, (midi - 69) / 12);
  }

  function rand(lo, hi) {
    return lo + Math.random() * (hi - lo);
  }

  function connectPan(node, pan, dest) {
    if (canPan && pan) {
      try {
        var p = ctx.createStereoPanner();
        p.pan.value = clamp(pan, -1, 1);
        node.connect(p);
        p.connect(dest);
        return;
      } catch (_) { /* fall through */ }
    }
    node.connect(dest);
  }

  function createNoiseBuffer(seconds, pink) {
    var sr = ctx.sampleRate;
    var len = Math.max(1, Math.floor(sr * seconds));
    var buf = ctx.createBuffer(1, len, sr);
    var data = buf.getChannelData(0);
    if (!pink) {
      for (var i = 0; i < len; i++) {
        data[i] = Math.random() * 2 - 1;
      }
    } else {
      // Paul Kellet pink-ish filter for warm steam, brushes, and woody thuds
      var b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
      for (var j = 0; j < len; j++) {
        var w = Math.random() * 2 - 1;
        b0 = 0.99886 * b0 + w * 0.0555179;
        b1 = 0.99332 * b1 + w * 0.0750759;
        b2 = 0.96900 * b2 + w * 0.1538520;
        b3 = 0.86650 * b3 + w * 0.3104856;
        b4 = 0.55000 * b4 + w * 0.5329522;
        b5 = -0.7616 * b5 - w * 0.0168980;
        data[j] = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362) * 0.11;
        b6 = w * 0.115926;
      }
    }
    return buf;
  }

  function createImpulseResponse(seconds, decay) {
    var sr = ctx.sampleRate;
    var len = Math.max(1, Math.floor(sr * seconds));
    var buf = ctx.createBuffer(2, len, sr);
    var preDelay = Math.floor(sr * 0.014);
    for (var ch = 0; ch < 2; ch++) {
      var data = buf.getChannelData(ch);
      var lp = 0;
      for (var i = 0; i < len; i++) {
        if (i < preDelay) {
          data[i] = 0;
          continue;
        }
        var t = (i - preDelay) / (len - preDelay);
        var env = Math.pow(1 - t, decay);
        var raw = (Math.random() * 2 - 1) * env;
        // Gentle high-frequency damping so tail sounds like wood/stone hall
        var damp = 0.28 + 0.42 * (1 - t);
        lp += damp * (raw - lp);
        data[i] = lp;
      }
    }
    return buf;
  }

  function ensureContext() {
    if (ctx) return true;
    if (!AC) return false;
    try {
      ctx = new AC();
    } catch (_) {
      ctx = null;
      return false;
    }
    canPan = typeof ctx.createStereoPanner === 'function';

    // Master chain: music + sfx -> masterGain -> gentle compressor -> destination
    compressor = ctx.createDynamicsCompressor();
    compressor.threshold.value = -10;
    compressor.knee.value = 18;
    compressor.ratio.value = 4;
    compressor.attack.value = 0.008;
    compressor.release.value = 0.18;
    compressor.connect(ctx.destination);

    masterGain = ctx.createGain();
    masterGain.gain.value = masterMuted ? 0 : 1;
    masterGain.connect(compressor);

    musicGain = ctx.createGain();
    musicGain.gain.value = musicEnabled ? musicVolume : 0;
    musicGain.connect(masterGain);

    sfxGain = ctx.createGain();
    sfxGain.gain.value = 0.88;
    sfxGain.connect(masterGain);

    // Cohesive wooden-hall reverb send
    reverbNode = ctx.createConvolver();
    reverbNode.buffer = createImpulseResponse(1.85, 2.7);
    reverbSend = ctx.createGain();
    reverbSend.gain.value = 0.26;
    reverbSend.connect(reverbNode);
    reverbNode.connect(musicGain);

    sfxReverbSend = ctx.createGain();
    sfxReverbSend.gain.value = 0.18;
    var sfxVerbOut = ctx.createGain();
    sfxVerbOut.gain.value = 0.38;
    try {
      var sfxRev = ctx.createConvolver();
      sfxRev.buffer = createImpulseResponse(1.15, 3.1);
      sfxReverbSend.connect(sfxRev);
      sfxRev.connect(sfxVerbOut);
      sfxVerbOut.connect(sfxGain);
    } catch (_) {
      // Fallback: no SFX reverb if convolver fails
    }

    // Layer buses
    layerGains.calm = ctx.createGain();
    layerGains.combat = ctx.createGain();
    layerGains.boss = ctx.createGain();
    layerGains.overdrive = ctx.createGain();

    layerGains.calm.gain.value = 0.85;
    layerGains.combat.gain.value = 0;
    layerGains.boss.gain.value = 0;
    layerGains.overdrive.gain.value = 0;

    layerGains.calm.connect(musicGain);
    layerGains.combat.connect(musicGain);
    layerGains.boss.connect(musicGain);
    layerGains.overdrive.connect(musicGain);

    noiseWhite = createNoiseBuffer(2.0, false);
    noisePink = createNoiseBuffer(2.0, true);

    applyGains(true);
    return true;
  }

  function applyGains(immediate) {
    if (!ctx || !masterGain) return;
    var t = ctx.currentTime;
    var targetMaster = masterMuted ? 0 : 1;
    var targetMusic = musicEnabled ? musicVolume : 0;

    var inTitle = !!state.titleScreen;
    // Pause ducks music softly to 22% rather than dead cut (keep full volume on title screen)
    if (state.paused && !inTitle) targetMusic *= 0.22;

    var calmT = inTitle ? 0.92 : (state.inBoss ? 0.72 : 0.88);
    var combatT = (inTitle || state.paused) ? 0.0 : ((state.inCombat || state.inBoss || state.inOverdrive) ? 0.92 : 0.0);
    var bossT = (inTitle || state.paused) ? 0.0 : (state.inBoss ? 0.95 : 0.0);
    var overT = (inTitle || state.paused) ? 0.0 : (state.inOverdrive ? 0.92 : 0.0);

    if (immediate) {
      masterGain.gain.setValueAtTime(targetMaster, t);
      musicGain.gain.setValueAtTime(targetMusic, t);
      layerGains.calm.gain.setValueAtTime(calmT, t);
      layerGains.combat.gain.setValueAtTime(combatT, t);
      layerGains.boss.gain.setValueAtTime(bossT, t);
      layerGains.overdrive.gain.setValueAtTime(overT, t);
    } else {
      masterGain.gain.setTargetAtTime(targetMaster, t, 0.03);
      musicGain.gain.setTargetAtTime(targetMusic, t, 0.09);
      layerGains.calm.gain.setTargetAtTime(calmT, t, 0.28);
      layerGains.combat.gain.setTargetAtTime(combatT, t, 0.24);
      layerGains.boss.gain.setTargetAtTime(bossT, t, 0.22);
      layerGains.overdrive.gain.setTargetAtTime(overT, t, 0.16);
    }
  }

  // ---------------------------------------------------------------------------
  // INSTRUMENT SYNTHESIS (Zero clicks, rich timbres, GC-safe one-shot voices)
  // ---------------------------------------------------------------------------

  function envGain(g, t, peak, atk, dur, rel) {
    var safePeak = Math.max(0.0002, peak);
    var a = Math.max(0.002, atk);
    var r = Math.max(0.008, rel);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(safePeak, t + a);
    if (dur > a + 0.004) {
      g.gain.setValueAtTime(safePeak * 0.96, t + dur);
    }
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur + r);
  }

  function playPluck(bus, t, midi, dur, vol, opts) {
    opts = opts || {};
    var freq = midiToHz(midi);
    var detune = opts.detune || 0;
    var bright = opts.bright || 2800;
    var rev = opts.reverb || 0.22;
    var pan = opts.pan || 0;

    var osc1 = ctx.createOscillator();
    osc1.type = opts.wave || 'triangle';
    osc1.frequency.setValueAtTime(freq, t);
    if (opts.slideFrom) {
      osc1.frequency.setValueAtTime(midiToHz(opts.slideFrom), t);
      osc1.frequency.exponentialRampToValueAtTime(freq, t + Math.min(0.06, dur * 0.4));
    }

    var osc2 = ctx.createOscillator();
    osc2.type = opts.wave2 || 'sawtooth';
    osc2.frequency.setValueAtTime(freq * (opts.harmonic || 1), t);
    osc2.detune.setValueAtTime(detune + 4, t);

    var g2 = ctx.createGain();
    g2.gain.value = opts.mix2 != null ? opts.mix2 : 0.28;

    var filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.Q.value = opts.q || 1.8;
    filter.frequency.setValueAtTime(Math.max(400, bright), t);
    filter.frequency.exponentialRampToValueAtTime(Math.max(240, freq * 1.4), t + dur);

    var out = ctx.createGain();
    envGain(out, t, vol, opts.atk || 0.004, Math.min(0.025, dur * 0.15), dur);

    osc1.connect(filter);
    osc2.connect(g2);
    g2.connect(filter);
    filter.connect(out);
    connectPan(out, pan, bus);
    if (rev > 0) {
      var rg = ctx.createGain();
      rg.gain.value = rev;
      out.connect(rg);
      rg.connect(reverbSend);
    }

    var stopT = t + dur + 0.05;
    osc1.start(t);
    osc2.start(t);
    osc1.stop(stopT);
    osc2.stop(stopT);
  }

  function playFlute(bus, t, midi, dur, vol, pan) {
    var freq = midiToHz(midi);
    var osc = ctx.createOscillator();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq * 0.992, t);
    osc.frequency.exponentialRampToValueAtTime(freq, t + 0.035);

    var osc2 = ctx.createOscillator();
    osc2.type = 'triangle';
    osc2.frequency.setValueAtTime(freq * 2, t);
    var g2 = ctx.createGain();
    g2.gain.value = 0.12;

    // Gentle vibrato
    var lfo = ctx.createOscillator();
    lfo.type = 'sine';
    lfo.frequency.value = 5.2;
    var lfoG = ctx.createGain();
    lfoG.gain.value = freq * 0.007;
    lfo.connect(lfoG);
    lfoG.connect(osc.frequency);

    // Subtle breath puff
    var n = ctx.createBufferSource();
    n.buffer = noisePink;
    var bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = clamp(freq * 1.15, 700, 3200);
    bp.Q.value = 2.4;
    var ng = ctx.createGain();
    envGain(ng, t, vol * 0.22, 0.015, Math.min(0.05, dur * 0.3), dur * 0.6);

    var out = ctx.createGain();
    envGain(out, t, vol, 0.038, Math.max(0.05, dur - 0.09), 0.11);

    osc.connect(out);
    osc2.connect(g2);
    g2.connect(out);
    n.connect(bp);
    bp.connect(ng);
    ng.connect(out);

    connectPan(out, pan || 0, bus);
    var rg = ctx.createGain();
    rg.gain.value = 0.38;
    out.connect(rg);
    rg.connect(reverbSend);

    var stopT = t + dur + 0.16;
    lfo.start(t);
    osc.start(t);
    osc2.start(t);
    n.start(t);
    lfo.stop(stopT);
    osc.stop(stopT);
    osc2.stop(stopT);
    n.stop(stopT);
  }

  function playMarimba(bus, t, midi, dur, vol, pan) {
    var freq = midiToHz(midi);
    var osc = ctx.createOscillator();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq, t);

    var overtone = ctx.createOscillator();
    overtone.type = 'sine';
    overtone.frequency.setValueAtTime(freq * 4, t);
    var og = ctx.createGain();
    envGain(og, t, vol * 0.28, 0.002, 0.01, Math.min(0.07, dur * 0.35));

    var out = ctx.createGain();
    envGain(out, t, vol, 0.003, 0.012, dur);

    osc.connect(out);
    overtone.connect(og);
    og.connect(out);
    connectPan(out, pan || 0, bus);

    var rg = ctx.createGain();
    rg.gain.value = 0.18;
    out.connect(rg);
    rg.connect(reverbSend);

    var stopT = t + dur + 0.05;
    osc.start(t);
    overtone.start(t);
    osc.stop(stopT);
    overtone.stop(stopT);
  }

  function playBrass(bus, t, midi, dur, vol, opts) {
    opts = opts || {};
    var freq = midiToHz(midi);
    var isLow = midi < 50;
    var osc1 = ctx.createOscillator();
    var osc2 = ctx.createOscillator();
    osc1.type = 'sawtooth';
    osc2.type = 'sawtooth';
    osc1.frequency.setValueAtTime(freq, t);
    osc2.frequency.setValueAtTime(freq, t);
    osc1.detune.setValueAtTime(-6, t);
    osc2.detune.setValueAtTime(6, t);

    var filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.Q.value = opts.q || (isLow ? 2.2 : 1.4);
    var atk = opts.atk || (isLow ? 0.025 : 0.02);
    var peakCut = opts.cutoff || (isLow ? 900 : 2200);
    filter.frequency.setValueAtTime(Math.max(180, freq * 1.4), t);
    filter.frequency.exponentialRampToValueAtTime(peakCut, t + atk + 0.03);
    filter.frequency.exponentialRampToValueAtTime(Math.max(220, peakCut * 0.45), t + dur);

    var out = ctx.createGain();
    envGain(out, t, vol, atk, Math.max(0.04, dur * 0.72), opts.rel || 0.14);

    osc1.connect(filter);
    osc2.connect(filter);
    filter.connect(out);
    connectPan(out, opts.pan || 0, bus);

    var revBus = opts.sfx ? sfxReverbSend : reverbSend;
    var rg = ctx.createGain();
    rg.gain.value = opts.reverb != null ? opts.reverb : 0.28;
    out.connect(rg);
    rg.connect(revBus);

    var stopT = t + dur + (opts.rel || 0.14) + 0.05;
    osc1.start(t);
    osc2.start(t);
    osc1.stop(stopT);
    osc2.stop(stopT);
  }

  function playStrings(bus, t, midi, dur, vol, opts) {
    opts = opts || {};
    var freq = midiToHz(midi);
    var o1 = ctx.createOscillator();
    var o2 = ctx.createOscillator();
    o1.type = opts.wave || 'sawtooth';
    o2.type = 'triangle';
    o1.frequency.setValueAtTime(freq, t);
    o2.frequency.setValueAtTime(freq, t);
    o1.detune.setValueAtTime(-5, t);
    o2.detune.setValueAtTime(5, t);

    var filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(opts.cutoff || 1350, t);
    filter.Q.value = 0.8;

    var out = ctx.createGain();
    var atk = opts.atk || 0.08;
    var rel = opts.rel || 0.22;
    envGain(out, t, vol, atk, Math.max(0.06, dur - atk * 0.4), rel);

    o1.connect(filter);
    o2.connect(filter);
    filter.connect(out);
    connectPan(out, opts.pan || 0, bus);

    var rg = ctx.createGain();
    rg.gain.value = opts.reverb != null ? opts.reverb : 0.34;
    out.connect(rg);
    rg.connect(reverbSend);

    var stopT = t + dur + rel + 0.06;
    o1.start(t);
    o2.start(t);
    o1.stop(stopT);
    o2.stop(stopT);
  }

  function playChoirPad(bus, t, midiList, dur, vol) {
    // Vowel-formant Nordic choir pad: warm dual bandpass ("Ah" / "Oh") + sub anchor
    var atk = Math.min(0.45, dur * 0.32);
    var rel = 0.55;
    var mix = ctx.createGain();
    envGain(mix, t, vol, atk, Math.max(0.1, dur - atk * 0.5), rel);

    var f1 = ctx.createBiquadFilter();
    f1.type = 'bandpass';
    f1.frequency.value = 480;
    f1.Q.value = 2.6;

    var f2 = ctx.createBiquadFilter();
    f2.type = 'bandpass';
    f2.frequency.value = 1040;
    f2.Q.value = 3.2;

    var subLP = ctx.createBiquadFilter();
    subLP.type = 'lowpass';
    subLP.frequency.value = 340;

    var sum = ctx.createGain();
    sum.gain.value = 0.42;
    f1.connect(mix);
    f2.connect(mix);
    subLP.connect(mix);
    sum.connect(f1);
    sum.connect(f2);
    sum.connect(subLP);

    mix.connect(bus);
    var rg = ctx.createGain();
    rg.gain.value = 0.52;
    mix.connect(rg);
    rg.connect(reverbSend);

    var stopT = t + dur + rel + 0.08;
    for (var i = 0; i < midiList.length; i++) {
      var o = ctx.createOscillator();
      o.type = i === 0 ? 'triangle' : 'sawtooth';
      o.frequency.setValueAtTime(midiToHz(midiList[i]), t);
      o.detune.setValueAtTime((i - 1) * 5.5, t);
      o.connect(sum);
      o.start(t);
      o.stop(stopT);
    }
  }

  function playChime(bus, t, midi, dur, vol, opts) {
    opts = opts || {};
    var freq = midiToHz(midi);
    var ratios = opts.ratios || [1, 2.0, 2.756, 4.07];
    var amps = opts.amps || [1.0, 0.45, 0.25, 0.14];
    var out = ctx.createGain();
    out.gain.value = 1.0;
    connectPan(out, opts.pan || 0, bus);

    var revBus = opts.sfx ? sfxReverbSend : reverbSend;
    var rg = ctx.createGain();
    rg.gain.value = opts.reverb != null ? opts.reverb : 0.48;
    out.connect(rg);
    rg.connect(revBus);

    var stopT = t + dur + 0.08;
    for (var i = 0; i < ratios.length; i++) {
      var o = ctx.createOscillator();
      o.type = 'sine';
      o.frequency.setValueAtTime(freq * ratios[i], t);
      var g = ctx.createGain();
      var pDur = dur / (1 + i * 0.45);
      envGain(g, t, vol * amps[i], 0.002, 0.008, pDur);
      o.connect(g);
      g.connect(out);
      o.start(t);
      o.stop(stopT);
    }
  }

  function playBass(bus, t, midi, dur, vol, wave) {
    var freq = midiToHz(midi);
    var o = ctx.createOscillator();
    o.type = wave || 'triangle';
    o.frequency.setValueAtTime(freq, t);

    var sub = ctx.createOscillator();
    sub.type = 'sine';
    sub.frequency.setValueAtTime(freq >= 60 ? freq * 0.5 : freq, t);
    var sg = ctx.createGain();
    sg.gain.value = 0.28;

    var lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.setValueAtTime(520, t);
    lp.frequency.exponentialRampToValueAtTime(180, t + dur);

    var out = ctx.createGain();
    envGain(out, t, vol, 0.009, Math.max(0.03, dur * 0.55), Math.min(0.14, dur * 0.5));

    o.connect(lp);
    sub.connect(sg);
    sg.connect(lp);
    lp.connect(out);
    out.connect(bus);

    var stopT = t + dur + 0.16;
    o.start(t);
    sub.start(t);
    o.stop(stopT);
    sub.stop(stopT);
  }

  // Percussion
  function playKick(bus, t, vol, pitchStart, pitchEnd, dur) {
    var d = dur || 0.2;
    var o = ctx.createOscillator();
    o.type = 'sine';
    o.frequency.setValueAtTime(pitchStart || 132, t);
    o.frequency.exponentialRampToValueAtTime(pitchEnd || 42, t + Math.min(0.1, d * 0.6));

    var out = ctx.createGain();
    envGain(out, t, vol, 0.003, 0.02, d);
    o.connect(out);
    out.connect(bus);
    o.start(t);
    o.stop(t + d + 0.04);
  }

  function playSnare(bus, t, vol, crisp) {
    var n = ctx.createBufferSource();
    n.buffer = noiseWhite;
    var bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = crisp ? 2200 : 1650;
    bp.Q.value = crisp ? 1.1 : 1.4;
    var ng = ctx.createGain();
    envGain(ng, t, vol * 0.72, 0.002, 0.012, crisp ? 0.11 : 0.085);
    n.connect(bp);
    bp.connect(ng);
    connectPan(ng, 0.08, bus);

    // Subtle body snap
    var b = ctx.createOscillator();
    b.type = 'triangle';
    b.frequency.setValueAtTime(210, t);
    b.frequency.exponentialRampToValueAtTime(115, t + 0.055);
    var bg = ctx.createGain();
    envGain(bg, t, vol * 0.36, 0.002, 0.006, 0.06);
    b.connect(bg);
    bg.connect(bus);

    n.start(t);
    b.start(t);
    n.stop(t + 0.16);
    b.stop(t + 0.09);
  }

  function playTom(bus, t, vol, freq, pan) {
    var o = ctx.createOscillator();
    o.type = 'triangle';
    o.frequency.setValueAtTime(freq * 1.45, t);
    o.frequency.exponentialRampToValueAtTime(freq, t + 0.09);
    var out = ctx.createGain();
    envGain(out, t, vol, 0.003, 0.016, 0.18);
    o.connect(out);
    connectPan(out, pan || 0, bus);
    o.start(t);
    o.stop(t + 0.24);
  }

  function playHiHat(bus, t, vol, open, pan) {
    var n = ctx.createBufferSource();
    n.buffer = noiseWhite;
    var hp = ctx.createBiquadFilter();
    hp.type = 'highpass';
    hp.frequency.value = open ? 6200 : 7800;
    var ng = ctx.createGain();
    envGain(ng, t, vol, 0.001, 0.006, open ? 0.13 : 0.042);
    n.connect(hp);
    hp.connect(ng);
    connectPan(ng, pan || 0.22, bus);
    n.start(t);
    n.stop(t + (open ? 0.18 : 0.07));
  }

  function playDarbuka(bus, t, type, vol) {
    if (type === 'D') {
      // Doum: deep resonant goblet skin
      var o = ctx.createOscillator();
      o.type = 'sine';
      o.frequency.setValueAtTime(165, t);
      o.frequency.exponentialRampToValueAtTime(76, t + 0.11);
      var g = ctx.createGain();
      envGain(g, t, vol, 0.002, 0.018, 0.21);
      o.connect(g);
      g.connect(bus);
      o.start(t);
      o.stop(t + 0.26);
    } else {
      // Tek (crisp) or Ka (softer off-hand)
      var isTek = type === 't';
      var n = ctx.createBufferSource();
      n.buffer = noiseWhite;
      var bp = ctx.createBiquadFilter();
      bp.type = 'bandpass';
      bp.frequency.value = isTek ? 3300 : 2100;
      bp.Q.value = isTek ? 2.4 : 1.9;
      var ng = ctx.createGain();
      envGain(ng, t, vol * (isTek ? 0.8 : 0.45), 0.001, 0.008, isTek ? 0.055 : 0.04);
      n.connect(bp);
      bp.connect(ng);
      connectPan(ng, isTek ? 0.18 : -0.18, bus);
      n.start(t);
      n.stop(t + 0.09);

      var rim = ctx.createOscillator();
      rim.type = 'triangle';
      rim.frequency.setValueAtTime(isTek ? 620 : 410, t);
      rim.frequency.exponentialRampToValueAtTime(isTek ? 290 : 220, t + 0.03);
      var rg = ctx.createGain();
      envGain(rg, t, vol * (isTek ? 0.28 : 0.16), 0.001, 0.004, 0.035);
      rim.connect(rg);
      rg.connect(bus);
      rim.start(t);
      rim.stop(t + 0.06);
    }
  }

  function playTimpani(bus, t, midi, vol, pan) {
    var freq = midiToHz(midi);
    var o = ctx.createOscillator();
    o.type = 'sine';
    o.frequency.setValueAtTime(freq * 1.18, t);
    o.frequency.exponentialRampToValueAtTime(freq, t + 0.075);

    var o2 = ctx.createOscillator();
    o2.type = 'triangle';
    o2.frequency.setValueAtTime(freq * 1.5, t);
    var g2 = ctx.createGain();
    envGain(g2, t, vol * 0.22, 0.004, 0.01, 0.18);

    // Soft mallet thump
    var n = ctx.createBufferSource();
    n.buffer = noisePink;
    var lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 340;
    var ng = ctx.createGain();
    envGain(ng, t, vol * 0.42, 0.002, 0.01, 0.08);

    var out = ctx.createGain();
    envGain(out, t, vol, 0.004, 0.025, 0.42);
    o.connect(out);
    o2.connect(g2);
    g2.connect(out);
    n.connect(lp);
    lp.connect(ng);
    ng.connect(out);
    connectPan(out, pan || -0.15, bus);

    var rg = ctx.createGain();
    rg.gain.value = 0.24;
    out.connect(rg);
    rg.connect(reverbSend);

    o.start(t);
    o2.start(t);
    n.start(t);
    o.stop(t + 0.5);
    o2.stop(t + 0.3);
    n.stop(t + 0.14);
  }

  function playWarDrum(bus, t, vol, big) {
    var dur = big ? 0.42 : 0.24;
    var o = ctx.createOscillator();
    o.type = 'sine';
    o.frequency.setValueAtTime(big ? 112 : 145, t);
    o.frequency.exponentialRampToValueAtTime(big ? 38 : 62, t + 0.16);
    var g = ctx.createGain();
    envGain(g, t, vol, 0.004, 0.03, dur);
    o.connect(g);
    g.connect(bus);

    var n = ctx.createBufferSource();
    n.buffer = noisePink;
    var lp = ctx.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = big ? 480 : 720;
    var ng = ctx.createGain();
    envGain(ng, t, vol * 0.45, 0.002, 0.012, 0.12);
    n.connect(lp);
    lp.connect(ng);
    ng.connect(bus);

    var rg = ctx.createGain();
    rg.gain.value = big ? 0.36 : 0.22;
    g.connect(rg);
    rg.connect(reverbSend);

    o.start(t);
    n.start(t);
    o.stop(t + dur + 0.08);
    n.stop(t + 0.18);
  }

  // ---------------------------------------------------------------------------
  // 5-SEASON COMPOSITIONAL DATA (4-bar evolving themes, 16 steps/bar)
  // ---------------------------------------------------------------------------
  var SEASONS = [
    // 0: Spring — D Major Pentatonic pastoral harp/flute + warm bass + light march
    {
      bpm: 112,
      roots: [50, 47, 43, 45], // D, B, G, A
      chords: [
        [50, 54, 57, 62],
        [47, 50, 54, 59],
        [43, 47, 50, 55],
        [45, 49, 52, 57]
      ],
      harpPat: [0, 1, 2, 3, 2, 1, 3, 2, 0, 2, 1, 3, 2, 1, 2, 3],
      melody: [
        // bar 0
        74, 0, 0, 76, 78, 0, 74, 0, 81, 0, 78, 0, 76, 0, 0, 0,
        // bar 1
        74, 0, 71, 0, 74, 0, 76, 0, 78, 0, 0, 0, 74, 0, 0, 0,
        // bar 2
        79, 0, 78, 0, 74, 0, 71, 0, 74, 0, 76, 0, 78, 0, 0, 0,
        // bar 3
        76, 0, 0, 74, 73, 0, 71, 0, 74, 0, 0, 0, 0, 0, 0, 0
      ],
      shimmer: [86, 81, 88, 90]
    },
    // 1: Summer — F Mixolydian heroic brass/marimba + driving snare/tom
    {
      bpm: 122,
      roots: [41, 39, 46, 48], // F, Eb, Bb, C
      chords: [
        [53, 57, 60, 65],
        [51, 55, 58, 63],
        [46, 50, 53, 58],
        [48, 52, 55, 60]
      ],
      marimbaPat: [0, -1, 2, 1, 3, -1, 2, 0, 1, 2, -1, 3, 2, 1, 0, -1],
      melody: [
        65, 0, 65, 0, 69, 0, 72, 0, 70, 0, 69, 0, 67, 0, 0, 0,
        63, 0, 67, 0, 70, 0, 75, 0, 74, 0, 70, 0, 67, 0, 0, 0,
        70, 0, 70, 0, 74, 0, 77, 0, 75, 0, 74, 0, 72, 0, 0, 0,
        72, 0, 70, 0, 69, 0, 67, 0, 65, 0, 0, 0, 0, 0, 0, 0
      ],
      shimmer: [89, 87, 82, 84]
    },
    // 2: Autumn — E Minor lute/strings arpeggio + warm cello pulse
    {
      bpm: 104,
      roots: [40, 36, 38, 35], // E, C, D, B
      chords: [
        [52, 55, 59, 64],
        [48, 52, 55, 60],
        [50, 54, 57, 62],
        [47, 50, 54, 59]
      ],
      lutePat: [0, 2, 1, 3, 2, 0, 3, 1, 0, 2, 3, 1, 2, 1, 3, 2],
      melody: [
        71, 0, 0, 0, 72, 0, 71, 0, 67, 0, 0, 0, 64, 0, 0, 0,
        72, 0, 0, 0, 74, 0, 76, 0, 72, 0, 0, 0, 67, 0, 0, 0,
        74, 0, 0, 0, 76, 0, 74, 0, 69, 0, 0, 0, 66, 0, 0, 0,
        71, 0, 69, 0, 67, 0, 66, 0, 64, 0, 0, 0, 0, 0, 0, 0
      ],
      shimmer: [88, 84, 86, 83]
    },
    // 3: Desert — A Phrygian dominant plucked oud + darbuka
    {
      bpm: 116,
      roots: [45, 46, 45, 43], // A, Bb, A, G
      chords: [
        [57, 61, 64, 69],
        [58, 62, 65, 70],
        [57, 61, 64, 69],
        [55, 58, 62, 67]
      ],
      oudMel: [
        69, 0, 70, 73, 74, 0, 73, 70, 69, 0, 64, 0, 69, 0, 0, 0,
        70, 0, 74, 0, 73, 70, 69, 0, 65, 0, 64, 0, 62, 0, 0, 0,
        69, 0, 70, 73, 76, 0, 74, 73, 70, 0, 69, 0, 73, 0, 0, 0,
        74, 0, 73, 70, 69, 0, 65, 64, 69, 0, 0, 0, 0, 0, 0, 0
      ],
      darbuka: ['D', '', 't', 'k', 'D', '', 't', '', 'D', '', 'k', 't', '', 'k', 't', 'k'],
      shimmer: [85, 86, 88, 82]
    },
    // 4: Winter — C Minor Nordic choir pad + crystalline chimes + deep war drums
    {
      bpm: 98,
      roots: [36, 44, 39, 46], // C, Ab, Eb, Bb
      chords: [
        [48, 51, 55, 60],
        [44, 48, 51, 56],
        [51, 55, 58, 63],
        [46, 50, 53, 58]
      ],
      chimes: [
        84, 0, 0, 0, 79, 0, 0, 0, 82, 0, 0, 0, 79, 0, 75, 0,
        80, 0, 0, 0, 75, 0, 0, 0, 79, 0, 0, 0, 72, 0, 0, 0,
        87, 0, 0, 0, 82, 0, 0, 0, 79, 0, 0, 0, 82, 0, 0, 0,
        82, 0, 0, 0, 77, 0, 0, 0, 74, 0, 0, 0, 0, 0, 0, 0
      ],
      shimmer: [96, 92, 91, 94]
    }
  ];

  // ---------------------------------------------------------------------------
  // LOOKAHEAD STEP SCHEDULER
  // ---------------------------------------------------------------------------
  function scheduleStep(stageIdx, bar, step, t, stepDur) {
    var s = SEASONS[stageIdx] || SEASONS[0];
    var gStep = bar * 16 + step;
    var rootMidi = s.roots[bar % s.roots.length];
    var chord = s.chords[bar % s.chords.length];
    var beatDur = stepDur * 4;
    var barDur = stepDur * 16;

    // Slight breath on stage transition
    if (t < stageFadeUntil) {
      return;
    }

    // ---- LAYER 0: CALM (Melody + Gentle Pad) ----
    var calmBus = layerGains.calm;

    if (stageIdx === 0) {
      // Spring: harp arpeggio + pastoral flute + soft pad on bar start
      if (step === 0) {
        playStrings(calmBus, t, chord[0], barDur, 0.08, { atk: 0.22, rel: 0.35, cutoff: 950, reverb: 0.42 });
        playStrings(calmBus, t, chord[2], barDur, 0.06, { atk: 0.25, rel: 0.35, cutoff: 1100, pan: 0.25, reverb: 0.42 });
      }
      if (step % 2 === 0) {
        var hNote = chord[s.harpPat[step % s.harpPat.length]];
        playPluck(calmBus, t, hNote + 12, stepDur * 3.1, step % 4 === 0 ? 0.13 : 0.095, {
          wave: 'triangle',
          wave2: 'sine',
          mix2: 0.35,
          bright: 2600,
          pan: (step % 4 === 0 ? -0.25 : 0.25),
          reverb: 0.34
        });
      }
      var fNote = s.melody[gStep];
      if (fNote) {
        var fDur = (s.melody[(gStep + 2) % 64] ? 2 : 3.5) * stepDur;
        playFlute(calmBus, t, fNote, fDur, 0.145, 0.08);
      }
    } else if (stageIdx === 1) {
      // Summer: marimba motif + heroic warm brass lead
      if (step === 0) {
        playStrings(calmBus, t, chord[0], barDur, 0.075, { atk: 0.18, rel: 0.28, cutoff: 1200, reverb: 0.32 });
      }
      var mIdx = s.marimbaPat[step % s.marimbaPat.length];
      if (mIdx >= 0) {
        playMarimba(calmBus, t, chord[mIdx] + 12, stepDur * 2.2, step % 4 === 0 ? 0.16 : 0.11, (step % 2 === 0 ? -0.24 : 0.24));
      }
      var sumNote = s.melody[gStep];
      if (sumNote) {
        playBrass(calmBus, t, sumNote, stepDur * 2.6, 0.095, { cutoff: 2100, pan: -0.05, reverb: 0.28, atk: 0.018, rel: 0.12 });
      }
    } else if (stageIdx === 2) {
      // Autumn: rolling lute arpeggio + expressive strings
      if (step === 0) {
        playStrings(calmBus, t, chord[0], barDur, 0.1, { atk: 0.3, rel: 0.45, cutoff: 1050, pan: -0.2, reverb: 0.46 });
        playStrings(calmBus, t, chord[1], barDur, 0.085, { atk: 0.32, rel: 0.45, cutoff: 1150, pan: 0.2, reverb: 0.46 });
      }
      if (step % 2 === 0) {
        var lNote = chord[s.lutePat[step % s.lutePat.length]];
        playPluck(calmBus, t, lNote, stepDur * 3.4, step % 4 === 0 ? 0.145 : 0.1, {
          wave: 'sawtooth',
          wave2: 'triangle',
          mix2: 0.45,
          bright: 1950,
          q: 2.0,
          pan: -0.22 + (step / 16) * 0.44,
          reverb: 0.38
        });
      }
      var aNote = s.melody[gStep];
      if (aNote) {
        playStrings(calmBus, t, aNote, stepDur * 4.2, 0.115, { atk: 0.06, rel: 0.28, cutoff: 1850, pan: 0.1, reverb: 0.44 });
      }
    } else if (stageIdx === 3) {
      // Desert: warm drone + exotic Phrygian dominant plucked oud
      if (step === 0) {
        playStrings(calmBus, t, rootMidi, barDur, 0.085, { atk: 0.25, rel: 0.4, cutoff: 680, reverb: 0.42 });
        playStrings(calmBus, t, rootMidi + 7, barDur, 0.055, { atk: 0.3, rel: 0.4, cutoff: 820, pan: 0.22, reverb: 0.42 });
      }
      var oNote = s.oudMel[gStep];
      if (oNote) {
        var slide = (oNote === 69 && step > 0) ? 70 : (oNote === 73 ? 72 : 0);
        playPluck(calmBus, t, oNote, stepDur * 2.5, 0.165, {
          wave: 'sawtooth',
          wave2: 'triangle',
          mix2: 0.32,
          bright: 2650,
          q: 2.4,
          slideFrom: slide,
          pan: 0.12,
          reverb: 0.36
        });
      } else if (step % 4 === 2) {
        // Drone double-pluck
        playPluck(calmBus, t, rootMidi + 12, stepDur * 1.8, 0.075, {
          wave: 'triangle',
          bright: 1500,
          pan: -0.25,
          reverb: 0.28
        });
      }
    } else {
      // Winter: Nordic choir pad + crystalline chimes
      if (step === 0) {
        playChoirPad(calmBus, t, chord, barDur, 0.19);
      }
      var cNote = s.chimes[gStep];
      if (cNote) {
        playChime(calmBus, t, cNote, 1.35, 0.12, { pan: (bar % 2 === 0 ? -0.28 : 0.28), reverb: 0.56 });
      } else if (step === 10 && bar % 2 === 1) {
        playChime(calmBus, t, chord[3] + 24, 0.95, 0.065, { pan: 0.32, reverb: 0.58 });
      }
    }

    // ---- LAYER 1: COMBAT (Driving Percussion + Bassline) ----
    var combatBus = layerGains.combat;

    if (stageIdx === 0) {
      // Spring: warm bass + light marching snare
      if (step % 4 === 0) {
        playBass(combatBus, t, rootMidi - 12 + (step === 8 ? 7 : 0), beatDur * 0.85, 0.24, 'triangle');
      }
      if (step === 0 || step === 8 || step === 10) playKick(combatBus, t, 0.24, 128, 44, 0.18);
      if (step === 4 || step === 12) playSnare(combatBus, t, 0.18, true);
      if (step === 14 || step === 15) playSnare(combatBus, t, step === 14 ? 0.08 : 0.11, true);
    } else if (stageIdx === 1) {
      // Summer: punchy syncopated bass + driving snare/tom rhythm
      if (step === 0 || step === 3 || step === 6 || step === 8 || step === 12 || step === 14) {
        var bOff = (step === 6 || step === 14) ? 7 : (step === 3 ? 5 : 0);
        playBass(combatBus, t, rootMidi - 12 + bOff, stepDur * 1.9, 0.25, 'sawtooth');
      }
      if (step === 0 || step === 6 || step === 8) playKick(combatBus, t, 0.29, 138, 42, 0.2);
      if (step === 4 || step === 12) playSnare(combatBus, t, 0.22, true);
      if (step === 10 || step === 13 || step === 15) {
        playTom(combatBus, t, 0.17, step === 10 ? 145 : (step === 13 ? 115 : 98), step === 13 ? 0.22 : -0.2);
      }
    } else if (stageIdx === 2) {
      // Autumn: warm cello pulse + earthy march
      if (step % 4 === 0) {
        playBass(combatBus, t, rootMidi - 12, beatDur * 0.96, 0.26, 'sawtooth');
        playStrings(combatBus, t, rootMidi, beatDur * 0.85, 0.13, { atk: 0.04, rel: 0.12, cutoff: 760, reverb: 0.2 });
      }
      if (step === 0 || step === 8) playKick(combatBus, t, 0.25, 118, 40, 0.22);
      if (step === 4 || step === 12) playSnare(combatBus, t, 0.15, false);
      if (step === 10 || step === 14) playTom(combatBus, t, 0.13, step === 10 ? 120 : 96, 0.16);
    } else if (stageIdx === 3) {
      // Desert: driving darbuka + modal bass pulse
      if (step === 0 || step === 4 || step === 8 || step === 12) {
        playBass(combatBus, t, rootMidi - 12, beatDur * 0.72, 0.24, 'triangle');
      }
      var dHit = s.darbuka[step];
      if (dHit) {
        playDarbuka(combatBus, t, dHit, dHit === 'D' ? 0.28 : (dHit === 't' ? 0.21 : 0.15));
      }
    } else {
      // Winter: deep war drums + rumbling Nordic cello/bass
      if (step % 8 === 0) {
        playBass(combatBus, t, rootMidi - 12, beatDur * 1.85, 0.28, 'triangle');
      }
      if (step === 0 || step === 10) playWarDrum(combatBus, t, 0.34, true);
      if (step === 6 || step === 12 || step === 14) playWarDrum(combatBus, t, step === 14 ? 0.18 : 0.23, false);
    }

    // ---- LAYER 2: BOSS (Dramatic Low Brass Stabs + Timpani Ostinato) ----
    var bossBus = layerGains.boss;
    if (step === 0 || step === 6 || step === 12) {
      var stabVol = step === 0 ? 0.2 : 0.145;
      playBrass(bossBus, t, rootMidi - 12, stepDur * 2.1, stabVol, { cutoff: 960, q: 2.3, atk: 0.016, rel: 0.16, reverb: 0.32 });
      playBrass(bossBus, t, rootMidi - 5, stepDur * 1.8, stabVol * 0.65, { cutoff: 1080, atk: 0.018, rel: 0.15, reverb: 0.32 });
    }
    if (step === 0 || step === 4 || step === 8 || step === 10 || step === 12 || step === 14) {
      var timpPitch = (step === 10 || step === 14) ? rootMidi - 5 : rootMidi - 12;
      playTimpani(bossBus, t, timpPitch, step % 4 === 0 ? 0.26 : 0.17, step % 8 === 0 ? -0.2 : 0.2);
    }

    // ---- LAYER 3: OVERDRIVE (Octave Harmonic Shimmer + Crisp Hi-Hat Energy) ----
    var overBus = layerGains.overdrive;
    if (step % 2 === 0) {
      var openHat = (step % 4 === 2);
      playHiHat(overBus, t, openHat ? 0.115 : 0.075, openHat, step % 4 === 0 ? -0.24 : 0.26);
    }
    if (step === 0 || step === 3 || step === 6 || step === 8 || step === 11 || step === 14) {
      var shNote = s.shimmer[(bar + (step >= 8 ? 1 : 0)) % s.shimmer.length];
      playChime(overBus, t, shNote + (step % 2 === 1 ? 3 : 0), 0.28, 0.068, {
        ratios: [1, 2.0],
        amps: [1.0, 0.55],
        pan: (step % 4 === 0 ? -0.35 : 0.35),
        reverb: 0.42
      });
    }
  }

  function schedulerTick() {
    if (!ctx || ctx.state !== 'running') return;
    var cur = ctx.currentTime;
    // Prevent catch-up burst if tab was suspended
    if (nextNoteTime < cur - 0.05) {
      nextNoteTime = cur + 0.03;
    }

    while (nextNoteTime < cur + SCHEDULE_AHEAD_SEC) {
      var st = clamp(state.stage | 0, 0, SEASONS.length - 1);
      if (st !== lastStageScheduled) {
        // Gentle harmonic breath on season change
        lastStageScheduled = st;
        currentStep = 0;
        currentBar = 0;
        stageFadeUntil = nextNoteTime + 0.08;
      }
      var s = SEASONS[st];
      var stepDur = 60.0 / s.bpm / 4.0;
      scheduleStep(st, currentBar, currentStep, nextNoteTime, stepDur);

      nextNoteTime += stepDur;
      currentStep++;
      if (currentStep >= 16) {
        currentStep = 0;
        currentBar = (currentBar + 1) % 4;
      }
    }
  }

  function startScheduler() {
    if (schedulerTimer !== null) return;
    if (!ctx) return;
    lastStageScheduled = clamp(state.stage | 0, 0, SEASONS.length - 1);
    currentStep = 0;
    currentBar = 0;
    stageFadeUntil = 0;
    nextNoteTime = ctx.currentTime + 0.05;
    schedulerTimer = root.setInterval(schedulerTick, LOOKAHEAD_MS);
  }

  // Re-sync clock cleanly when tab returns from background
  if (typeof document !== 'undefined' && document.addEventListener) {
    document.addEventListener('visibilitychange', function () {
      if (!ctx) return;
      if (document.visibilityState === 'visible' && ctx.state === 'running') {
        nextNoteTime = ctx.currentTime + 0.05;
      }
    });
  }

  // ---------------------------------------------------------------------------
  // LAYERED FOLEY & COMBAT SFX
  // ---------------------------------------------------------------------------
  function allowSfx(name, minGapMs) {
    var ms = Date.now();
    var prev = lastSfxAt[name] || 0;
    if (ms - prev < minGapMs) return false;
    lastSfxAt[name] = ms;
    return true;
  }

  function playSfx(name, opts) {
    if (masterMuted) return;
    if (!ensureContext()) return;
    if (ctx.state === 'suspended') return;
    opts = opts || {};

    var t = ctx.currentTime + 0.004;
    var vol = clamp(opts.volume != null ? opts.volume : 1.0, 0.05, 1.5);
    var pitch = clamp(opts.pitch != null ? opts.pitch : 1.0, 0.5, 2.0);

    switch (name) {
      case 'crit': {
        if (!allowSfx('crit', 55)) return;
        // Crisp impact crack (highpass burst + tight mid punch)
        var crack = ctx.createBufferSource();
        crack.buffer = noiseWhite;
        var hp = ctx.createBiquadFilter();
        hp.type = 'bandpass';
        hp.frequency.setValueAtTime(2900 * pitch, t);
        hp.Q.value = 1.2;
        var cg = ctx.createGain();
        envGain(cg, t, 0.34 * vol, 0.001, 0.008, 0.09);
        crack.connect(hp);
        hp.connect(cg);
        cg.connect(sfxGain);
        crack.start(t);
        crack.stop(t + 0.14);

        playKick(sfxGain, t, 0.28 * vol, 260 * pitch, 72, 0.12);
        // Bright harmonic brass/bell chime
        playBrass(sfxGain, t, 74, 0.22, 0.16 * vol, { cutoff: 3400, atk: 0.008, rel: 0.18, sfx: true, reverb: 0.28 });
        playChime(sfxGain, t + 0.01, 86, 0.55, 0.2 * vol, { sfx: true, reverb: 0.42 });
        playChime(sfxGain, t + 0.035, 93, 0.45, 0.12 * vol, { sfx: true, reverb: 0.42 });
        break;
      }

      case 'dodge': {
        if (!allowSfx('dodge', 120)) return;
        // Sleek aerodynamic whoosh (swept bandpass noise)
        var wn = ctx.createBufferSource();
        wn.buffer = noisePink;
        var wbp = ctx.createBiquadFilter();
        wbp.type = 'bandpass';
        wbp.Q.value = 2.1;
        wbp.frequency.setValueAtTime(340 * pitch, t);
        wbp.frequency.exponentialRampToValueAtTime(1950 * pitch, t + 0.12);
        wbp.frequency.exponentialRampToValueAtTime(480 * pitch, t + 0.3);
        var wg = ctx.createGain();
        envGain(wg, t, 0.42 * vol, 0.04, 0.09, 0.22);
        wn.connect(wbp);
        wbp.connect(wg);
        wg.connect(sfxGain);
        wn.start(t);
        wn.stop(t + 0.4);

        // Rewarding airy twin chime
        playChime(sfxGain, t + 0.07, 79, 0.42, 0.14 * vol, { sfx: true, reverb: 0.38, pan: -0.18 });
        playChime(sfxGain, t + 0.13, 86, 0.5, 0.16 * vol, { sfx: true, reverb: 0.42, pan: 0.18 });
        break;
      }

      case 'overdrive': {
        if (!allowSfx('overdrive', 300)) return;
        // Ascending heroic chord fanfare (D5 - F#5 - A5 - D6 brass + shimmering bells)
        var fanfare = [62, 66, 69, 74];
        for (var i = 0; i < fanfare.length; i++) {
          var nt = t + i * 0.065;
          playBrass(sfxGain, nt, fanfare[i], 0.52 - i * 0.04, (0.14 + i * 0.015) * vol, {
            cutoff: 2900,
            atk: 0.016,
            rel: 0.32,
            sfx: true,
            reverb: 0.36,
            pan: (i - 1.5) * 0.2
          });
        }
        playBrass(sfxGain, t + 0.02, 50, 0.72, 0.18 * vol, { cutoff: 1400, atk: 0.025, rel: 0.38, sfx: true, reverb: 0.32 });
        playChime(sfxGain, t + 0.24, 86, 0.95, 0.18 * vol, { sfx: true, reverb: 0.5 });
        playChime(sfxGain, t + 0.29, 93, 0.85, 0.12 * vol, { sfx: true, reverb: 0.5 });
        break;
      }

      case 'stepDust': {
        if (!allowSfx('stepDust', 140)) return;
        var pVar = rand(0.92, 1.09) * pitch;
        // Heavy woody clockwork thud
        var thud = ctx.createOscillator();
        thud.type = 'sine';
        thud.frequency.setValueAtTime(102 * pVar, t);
        thud.frequency.exponentialRampToValueAtTime(38 * pVar, t + 0.11);
        var tg = ctx.createGain();
        envGain(tg, t, 0.22 * vol, 0.004, 0.015, 0.14);
        thud.connect(tg);
        tg.connect(sfxGain);
        thud.start(t);
        thud.stop(t + 0.19);

        // Subtle steam-piston hiss
        var st = ctx.createBufferSource();
        st.buffer = noisePink;
        var sbp = ctx.createBiquadFilter();
        sbp.type = 'bandpass';
        sbp.frequency.setValueAtTime(2400 * pVar, t);
        sbp.frequency.exponentialRampToValueAtTime(1100 * pVar, t + 0.12);
        sbp.Q.value = 1.6;
        var sg = ctx.createGain();
        envGain(sg, t + 0.01, 0.1 * vol, 0.008, 0.02, 0.11);
        st.connect(sbp);
        sbp.connect(sg);
        sg.connect(sfxGain);
        st.start(t + 0.01);
        st.stop(t + 0.17);
        break;
      }

      case 'uiHover': {
        if (!allowSfx('uiHover', 45)) return;
        // Tactile warm wooden click
        var hv = rand(0.96, 1.05) * pitch;
        var o = ctx.createOscillator();
        o.type = 'triangle';
        o.frequency.setValueAtTime(520 * hv, t);
        o.frequency.exponentialRampToValueAtTime(270 * hv, t + 0.032);
        var og = ctx.createGain();
        envGain(og, t, 0.12 * vol, 0.002, 0.004, 0.038);
        o.connect(og);
        og.connect(sfxGain);
        o.start(t);
        o.stop(t + 0.055);
        break;
      }

      case 'uiStart': {
        if (!allowSfx('uiStart', 250)) return;
        // Heroic horn start sting (warm fifth bloom + sparkling crown chime)
        playBrass(sfxGain, t, 50, 0.65, 0.2 * vol, { cutoff: 1450, atk: 0.028, rel: 0.42, sfx: true, reverb: 0.38 });
        playBrass(sfxGain, t + 0.04, 57, 0.6, 0.17 * vol, { cutoff: 1850, atk: 0.03, rel: 0.4, sfx: true, reverb: 0.38, pan: -0.15 });
        playBrass(sfxGain, t + 0.09, 62, 0.68, 0.21 * vol, { cutoff: 2600, atk: 0.025, rel: 0.48, sfx: true, reverb: 0.42, pan: 0.15 });
        playChime(sfxGain, t + 0.12, 74, 0.85, 0.15 * vol, { sfx: true, reverb: 0.5 });
        playChime(sfxGain, t + 0.18, 81, 0.8, 0.1 * vol, { sfx: true, reverb: 0.5 });
        break;
      }

      default:
        break;
    }
  }

  // ---------------------------------------------------------------------------
  // PUBLIC API
  // ---------------------------------------------------------------------------
  var CastleAudio = {
    unlock: function () {
      if (!ensureContext()) return false;
      try {
        if (ctx.state === 'suspended') {
          var p = ctx.resume();
          if (p && typeof p.then === 'function') {
            p.then(function () {
              unlocked = true;
              applyGains(false);
              startScheduler();
            }).catch(function () { /* gesture blocked */ });
          }
        } else {
          unlocked = true;
        }
      } catch (_) {
        return false;
      }
      applyGains(false);
      startScheduler();
      return unlocked || (ctx && ctx.state === 'running');
    },

    setState: function (patch) {
      if (!patch || typeof patch !== 'object') return;
      var changed = false;
      if (typeof patch.stage === 'number' && !isNaN(patch.stage)) {
        var ns = clamp(Math.floor(patch.stage), 0, SEASONS.length - 1);
        if (ns !== state.stage) { state.stage = ns; changed = true; }
      }
      if (typeof patch.inCombat === 'boolean' && patch.inCombat !== state.inCombat) {
        state.inCombat = patch.inCombat; changed = true;
      }
      if (typeof patch.inBoss === 'boolean' && patch.inBoss !== state.inBoss) {
        state.inBoss = patch.inBoss; changed = true;
      }
      if (typeof patch.inOverdrive === 'boolean' && patch.inOverdrive !== state.inOverdrive) {
        state.inOverdrive = patch.inOverdrive; changed = true;
      }
      if (typeof patch.paused === 'boolean' && patch.paused !== state.paused) {
        state.paused = patch.paused; changed = true;
      }
      if (typeof patch.titleScreen === 'boolean' && patch.titleScreen !== state.titleScreen) {
        state.titleScreen = patch.titleScreen; changed = true;
      }
      if (changed) applyGains(false);
    },

    setMusicEnabled: function (enabled) {
      musicEnabled = !!enabled;
      applyGains(false);
    },

    isMusicEnabled: function () {
      return musicEnabled;
    },

    setMusicVolume: function (vol) {
      if (typeof vol !== 'number' || isNaN(vol)) return;
      musicVolume = clamp(vol, 0, 1);
      applyGains(false);
    },

    setMasterMuted: function (muted) {
      masterMuted = !!muted;
      applyGains(false);
    },

    playSfx: playSfx
  };

  root.CastleAudio = CastleAudio;
})(typeof window !== 'undefined' ? window : globalThis);
