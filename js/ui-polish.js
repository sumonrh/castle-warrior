/* Castle Warrior — AAA Presentation, Title Screen, Tactical HUD & Feedback UI
 * Exposes window.CastleUI with:
 *   init(callbacks)
 *   showTitle(opts) / hideTitle() / isTitleOpen()
 *   update(state)
 *   notifyAction(actionName)
 *   showCallout(text, kind)
 */
(function (global) {
  'use strict';

  var DIFFS = ['rookie', 'veteran', 'warlord'];
  var COACH_SEQUENCE = [
    { id: 'walk',   key: 'W / S',          text: 'Walk the road' },
    { id: 'gun',    key: 'Z / Click',      text: 'Fire turret gun' },
    { id: 'rocket', key: 'X / R-Click',    text: 'Launch rocket' },
    { id: 'jump',   key: 'Space',          text: 'Jump over shells' },
    { id: 'camera', key: 'C',              text: 'Cycle camera view' }
  ];
  var COACH_MAX_MS = 30000;
  var MAX_CALLOUTS = 3;

  var SVG_CREST =
    '<svg class="cw-crest-emblem" viewBox="0 0 80 80" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
      '<defs>' +
        '<linearGradient id="cwGoldG" x1="0" y1="0" x2="0" y2="1">' +
          '<stop offset="0%" stop-color="#fff4bf"/>' +
          '<stop offset="55%" stop-color="#f7c948"/>' +
          '<stop offset="100%" stop-color="#c97d10"/>' +
        '</linearGradient>' +
        '<linearGradient id="cwShieldG" x1="0" y1="0" x2="0" y2="1">' +
          '<stop offset="0%" stop-color="#c94f1e"/>' +
          '<stop offset="100%" stop-color="#6b1d12"/>' +
        '</linearGradient>' +
      '</defs>' +
      /* Clockwork gear halo */
      '<circle cx="40" cy="40" r="30" stroke="url(#cwGoldG)" stroke-width="2.5" stroke-dasharray="6 4" opacity="0.88"/>' +
      '<circle cx="40" cy="40" r="24" fill="url(#cwShieldG)" stroke="url(#cwGoldG)" stroke-width="2.5"/>' +
      /* Stylized castle turret & battlements */
      '<path d="M25 51V31h5v4h4v-6h12v6h4v-4h5v20H25z" fill="#fffbf0" stroke="#4a2e18" stroke-width="2.2" stroke-linejoin="round"/>' +
      '<path d="M35 51V42a5 5 0 0 1 10 0v9H35z" fill="#4a2e18"/>' +
      '<rect x="30" y="37" width="3" height="5" rx="1" fill="#4a2e18"/>' +
      '<rect x="47" y="37" width="3" height="5" rx="1" fill="#4a2e18"/>' +
      /* Crown flag */
      '<path d="M40 29V15" stroke="#fffbf0" stroke-width="2.2" stroke-linecap="round"/>' +
      '<path d="M40 16l10 3.5-10 3.5V16z" fill="#f7c948" stroke="#4a2e18" stroke-width="1.4" stroke-linejoin="round"/>' +
      /* Inner clockwork dot */
      '<circle cx="40" cy="46" r="2" fill="#f7c948"/>' +
    '</svg>';

  var SVG_HERO_CASTLE =
    '<svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
      '<path d="M4 20V9h3v3h3V6h4v6h3V9h3v11H4z" fill="#fffbf0" stroke="#4a2e18" stroke-width="2" stroke-linejoin="round"/>' +
      '<rect x="10" y="14" width="4" height="6" rx="1.5" fill="#2a9d8f"/>' +
      '<path d="M12 6V2l5 2-5 2z" fill="#f7c948" stroke="#4a2e18" stroke-width="1.2" stroke-linejoin="round"/>' +
    '</svg>';

  var SVG_BOSS_CROWN =
    '<svg viewBox="0 0 24 18" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
      '<path d="M2 15L4 4l5 5 3-7 3 7 5-5 2 11H2z" fill="#f7c948" stroke="#4a2e18" stroke-width="2" stroke-linejoin="round"/>' +
      '<circle cx="12" cy="11" r="1.8" fill="#c94f1e"/>' +
    '</svg>';

  var SVG_FLAG =
    '<svg viewBox="0 0 14 20" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
      '<path d="M2 19V2" stroke="#4a2e18" stroke-width="2" stroke-linecap="round"/>' +
      '<path d="M2 2h10l-2.5 3.5L12 9H2V2z" fill="#2a9d8f" stroke="#4a2e18" stroke-width="1.3" stroke-linejoin="round"/>' +
    '</svg>';

  var state = {
    initialized: false,
    titleOpen: false,
    difficulty: 'rookie',
    hasSave: false,
    callbacks: {},
    els: {},
    radarMarkersKey: '',
    radarMarkerNodes: [],
    bossLastHpPct: 100,
    coachCompleted: {},
    coachElapsedMs: 0,
    coachLastTick: 0,
    coachDone: false,
    coachShownId: null,
    lastRadarLabel: '',
    lastRadarPct: -1,
    lastSeasonColor: '',
    lastPursuerTag: '',
    lastBossName: '',
    lastBossPhase: '',
    lastBossHpText: '',
    lastBossDistText: '',
    lastFeverLabel: '',
    lastFeverPct: -1
  };

  function clamp(v, lo, hi) {
    v = Number(v);
    if (!isFinite(v)) return lo;
    return v < lo ? lo : (v > hi ? hi : v);
  }

  function normalizePct(val) {
    var n = Number(val);
    if (!isFinite(n)) return 0;
    return clamp(n <= 1 && n >= 0 ? n * 100 : n, 0, 100);
  }

  function hasBlockingModal() {
    var overlays = document.querySelectorAll('.overlay.show');
    return overlays && overlays.length > 0;
  }

  function createEl(tag, attrs, html) {
    var el = document.createElement(tag);
    if (attrs) {
      var keys = Object.keys(attrs);
      for (var i = 0; i < keys.length; i++) {
        var k = keys[i];
        if (k === 'className') el.className = attrs[k];
        else if (k === 'text') el.textContent = attrs[k];
        else el.setAttribute(k, attrs[k]);
      }
    }
    if (html !== undefined) el.innerHTML = html;
    return el;
  }

  function ensureDom() {
    if (state.initialized) return;

    var root = document.body;

    /* 1. Title Overlay */
    var titleEl = document.getElementById('titleOverlay');
    if (!titleEl) {
      titleEl = createEl('div', {
        id: 'titleOverlay',
        role: 'dialog',
        'aria-modal': 'true',
        'aria-label': 'Castle Warrior Title Screen'
      },
        '<div class="cw-title-header">' +
          '<div class="cw-crest-wrap">' +
            '<span class="cw-crest-rule" aria-hidden="true"></span>' +
            SVG_CREST +
            '<span class="cw-crest-rule" aria-hidden="true"></span>' +
          '</div>' +
          '<h1 class="cw-title-text">Castle Warrior</h1>' +
          '<p class="cw-title-tagline">A Clockwork Siege Across Five Seasons</p>' +
        '</div>' +
        '<div class="cw-title-dock">' +
          '<div class="cw-save-pill" id="cwSavePill"></div>' +
          '<div class="cw-diff-pills" role="group" aria-label="Select difficulty">' +
            '<button type="button" class="cw-diff-pill active" data-diff="rookie">Rookie</button>' +
            '<button type="button" class="cw-diff-pill" data-diff="veteran">Veteran</button>' +
            '<button type="button" class="cw-diff-pill" data-diff="warlord">Warlord</button>' +
          '</div>' +
          '<div class="cw-title-actions">' +
            '<button type="button" class="cw-btn-primary" id="cwStartPrimary">March to Battle</button>' +
            '<button type="button" class="cw-btn-secondary" id="cwStartNew">New Campaign</button>' +
          '</div>' +
          '<div class="cw-controls-strip" aria-label="Controls">' +
            '<span class="cw-ctrl-item"><kbd>W/S</kbd> Walk</span>' +
            '<span class="cw-sep" aria-hidden="true">&middot;</span>' +
            '<span class="cw-ctrl-item"><kbd>A/D</kbd> Turn</span>' +
            '<span class="cw-sep" aria-hidden="true">&middot;</span>' +
            '<span class="cw-ctrl-item"><kbd>Space</kbd> Jump</span>' +
            '<span class="cw-sep" aria-hidden="true">&middot;</span>' +
            '<span class="cw-ctrl-item"><kbd>Z/Click</kbd> Gun</span>' +
            '<span class="cw-sep" aria-hidden="true">&middot;</span>' +
            '<span class="cw-ctrl-item"><kbd>X/Right-Click</kbd> Rocket</span>' +
            '<span class="cw-sep" aria-hidden="true">&middot;</span>' +
            '<span class="cw-ctrl-item"><kbd>C</kbd> Camera</span>' +
          '</div>' +
        '</div>'
      );
      root.appendChild(titleEl);
    }

    /* 2. Top-Center Tactical Stage Journey Radar */
    var radarEl = document.getElementById('stageRadar');
    if (!radarEl) {
      radarEl = createEl('div', {
        id: 'stageRadar',
        'aria-hidden': 'true'
      },
        '<div class="cw-radar-head">' +
          '<span id="cwRadarLabel">STAGE 1 &middot; SPRING</span>' +
          '<span class="cw-radar-pursuer-tag" id="cwRadarPursuerTag">HAZARD</span>' +
          '<span class="cw-radar-pct" id="cwRadarPct">0%</span>' +
        '</div>' +
        '<div class="cw-radar-track">' +
          '<div class="cw-radar-fill" id="cwRadarFill"></div>' +
          '<div class="cw-radar-disaster" id="cwRadarDisaster"></div>' +
          '<div class="cw-radar-markers" id="cwRadarMarkers"></div>' +
          '<div class="cw-marker flag" aria-hidden="true">' + SVG_FLAG + '</div>' +
          '<div class="cw-radar-hero" id="cwRadarHero">' + SVG_HERO_CASTLE + '</div>' +
        '</div>'
      );
      root.appendChild(radarEl);
    }

    /* 3. Dramatic Boss Health Bar */
    var bossEl = document.getElementById('bossBar');
    if (!bossEl) {
      bossEl = createEl('div', {
        id: 'bossBar',
        'aria-hidden': 'true'
      },
        '<div class="cw-boss-head">' +
          '<span class="cw-boss-name" id="cwBossName">BOSS FORTRESS</span>' +
          '<span class="cw-boss-phase" id="cwBossPhase">PHASE 1 &middot; SHIELDED</span>' +
        '</div>' +
        '<div class="cw-boss-track">' +
          '<div class="cw-boss-lag" id="cwBossLag"></div>' +
          '<div class="cw-boss-fill" id="cwBossFill"></div>' +
          '<div class="cw-boss-segments"></div>' +
        '</div>' +
        '<div class="cw-boss-hp-text">' +
          '<span id="cwBossHpNums">0 / 0</span>' +
          '<span id="cwBossDist"></span>' +
        '</div>'
      );
      root.appendChild(bossEl);
    }

    /* 4. Overdrive / Battle Fever Bar */
    var feverEl = document.getElementById('feverBar');
    if (!feverEl) {
      feverEl = createEl('div', {
        id: 'feverBar',
        'aria-hidden': 'true'
      },
        '<div class="cw-fever-head">' +
          '<span id="cwFeverLabel">BATTLE FEVER</span>' +
          '<span class="cw-fever-pct" id="cwFeverPct">0%</span>' +
        '</div>' +
        '<div class="cw-fever-track">' +
          '<div class="cw-fever-fill" id="cwFeverFill"></div>' +
        '</div>'
      );
      root.appendChild(feverEl);
    }

    /* 5. Contextual Auto-Fading Controls Coach */
    var coachEl = document.getElementById('coachHint');
    if (!coachEl) {
      coachEl = createEl('div', {
        id: 'coachHint',
        'aria-hidden': 'true'
      },
        '<span class="cw-coach-key" id="cwCoachKey">W / S</span>' +
        '<span id="cwCoachText">Walk the road</span>' +
        '<span class="cw-coach-step" id="cwCoachStep">1/5</span>'
      );
      root.appendChild(coachEl);
    }

    /* 6. Callout Popups Container */
    var calloutEl = document.getElementById('calloutLayer');
    if (!calloutEl) {
      calloutEl = createEl('div', {
        id: 'calloutLayer',
        'aria-live': 'polite'
      });
      root.appendChild(calloutEl);
    }

    state.els = {
      title: titleEl,
      savePill: titleEl.querySelector('#cwSavePill'),
      startPrimary: titleEl.querySelector('#cwStartPrimary'),
      startNew: titleEl.querySelector('#cwStartNew'),
      diffPills: Array.prototype.slice.call(titleEl.querySelectorAll('.cw-diff-pill')),
      radar: radarEl,
      radarLabel: radarEl.querySelector('#cwRadarLabel'),
      radarPursuerTag: radarEl.querySelector('#cwRadarPursuerTag'),
      radarPct: radarEl.querySelector('#cwRadarPct'),
      radarFill: radarEl.querySelector('#cwRadarFill'),
      radarDisaster: radarEl.querySelector('#cwRadarDisaster'),
      radarMarkers: radarEl.querySelector('#cwRadarMarkers'),
      radarHero: radarEl.querySelector('#cwRadarHero'),
      boss: bossEl,
      bossName: bossEl.querySelector('#cwBossName'),
      bossPhase: bossEl.querySelector('#cwBossPhase'),
      bossLag: bossEl.querySelector('#cwBossLag'),
      bossFill: bossEl.querySelector('#cwBossFill'),
      bossHpNums: bossEl.querySelector('#cwBossHpNums'),
      bossDist: bossEl.querySelector('#cwBossDist'),
      fever: feverEl,
      feverLabel: feverEl.querySelector('#cwFeverLabel'),
      feverPct: feverEl.querySelector('#cwFeverPct'),
      feverFill: feverEl.querySelector('#cwFeverFill'),
      coach: coachEl,
      coachKey: coachEl.querySelector('#cwCoachKey'),
      coachText: coachEl.querySelector('#cwCoachText'),
      coachStep: coachEl.querySelector('#cwCoachStep'),
      callouts: calloutEl
    };

    /* Bind Difficulty Pills */
    state.els.diffPills.forEach(function (btn) {
      btn.addEventListener('click', function () {
        var d = btn.getAttribute('data-diff');
        setDifficulty(d);
        if (typeof state.callbacks.onDifficultyChange === 'function') {
          state.callbacks.onDifficultyChange(state.difficulty);
        }
      });
    });

    /* Bind Title Buttons */
    if (state.els.startPrimary) {
      state.els.startPrimary.addEventListener('click', function () {
        triggerStart(state.hasSave);
      });
    }
    if (state.els.startNew) {
      state.els.startNew.addEventListener('click', function () {
        triggerStart(false);
      });
    }

    state.initialized = true;
  }

  function setDifficulty(diff) {
    var d = String(diff || 'rookie').toLowerCase();
    if (DIFFS.indexOf(d) === -1) d = 'rookie';
    state.difficulty = d;
    if (!state.els.diffPills) return;
    state.els.diffPills.forEach(function (btn) {
      btn.classList.toggle('active', btn.getAttribute('data-diff') === d);
    });
  }

  function triggerStart(isContinue) {
    var diff = state.difficulty;
    hideTitle();
    if (typeof state.callbacks.onStart === 'function') {
      state.callbacks.onStart(diff, !!isContinue);
    }
  }

  function init(callbacks) {
    state.callbacks = callbacks && typeof callbacks === 'object' ? callbacks : {};
    ensureDom();
    if (state.callbacks.difficulty) {
      setDifficulty(state.callbacks.difficulty);
    }
    return CastleUI;
  }

  function showTitle(opts) {
    ensureDom();
    opts = opts || {};
    state.hasSave = !!opts.hasSave;
    if (opts.difficulty) setDifficulty(opts.difficulty);

    if (state.els.startPrimary) {
      state.els.startPrimary.textContent = state.hasSave ? 'Continue Campaign' : 'March to Battle';
    }
    if (state.els.startNew) {
      state.els.startNew.classList.toggle('show', state.hasSave);
    }
    if (state.els.savePill) {
      var summary = '';
      if (state.hasSave) {
        if (opts.saveSummary) {
          summary = String(opts.saveSummary);
        } else if (opts.stageName) {
          var sNum = opts.stage ? Number(opts.stage) : 1;
          summary = 'Saved · Stage ' + sNum + ' · ' + opts.stageName;
        } else {
          summary = 'Campaign Save Found';
        }
      }
      state.els.savePill.textContent = summary;
      state.els.savePill.classList.toggle('show', !!summary);
    }

    state.titleOpen = true;
    document.body.classList.add('cw-title-open');
    state.els.title.classList.add('show');
    if (state.els.radar) state.els.radar.classList.remove('show');
    if (state.els.boss) state.els.boss.classList.remove('show');
    if (state.els.fever) state.els.fever.classList.remove('show');
    if (state.els.coach) state.els.coach.classList.remove('show');
  }

  function hideTitle() {
    if (!state.initialized) return;
    state.titleOpen = false;
    document.body.classList.remove('cw-title-open');
    if (state.els.title) state.els.title.classList.remove('show');
    state.coachLastTick = Date.now();
  }

  function isTitleOpen() {
    return !!state.titleOpen;
  }

  function classifyEnemy(e) {
    if (!e) return 'watchtower';
    if (e.isBoss || e.type === 'boss' || e.kind === 'boss') return 'boss';
    var t = String(e.type || e.kind || '').toLowerCase();
    if (t.indexOf('checkpost') !== -1 || t.indexOf('gate') !== -1 || t.indexOf('barrier') !== -1) return 'checkpost';
    if (t.indexOf('watch') !== -1 || t.indexOf('tower') !== -1 || t.indexOf('turret') !== -1) return 'watchtower';
    return 'special';
  }

  function updateRadarMarkers(enemies) {
    if (!state.els.radarMarkers) return;
    var list = Array.isArray(enemies) ? enemies : [];

    var layoutKey = list.length + ':';
    for (var i = 0; i < list.length; i++) {
      var e = list[i];
      if (!e) continue;
      var cls = classifyEnemy(e);
      var rawP = e.progress !== undefined ? e.progress : (e.pct !== undefined ? e.pct : (cls === 'boss' ? 96 : 50));
      layoutKey += cls + '@' + Math.round(normalizePct(rawP) * 10) + '|';
    }

    if (layoutKey !== state.radarMarkersKey) {
      state.radarMarkersKey = layoutKey;
      state.els.radarMarkers.innerHTML = '';
      state.radarMarkerNodes = [];

      for (var j = 0; j < list.length; j++) {
        var enemy = list[j];
        if (!enemy) {
          state.radarMarkerNodes.push(null);
          continue;
        }
        var kind = classifyEnemy(enemy);
        var rawPos = enemy.progress !== undefined ? enemy.progress : (enemy.pct !== undefined ? enemy.pct : (kind === 'boss' ? 96 : 50));
        var pct = normalizePct(rawPos);
        if (kind === 'boss' && pct > 97) pct = 97;
        var m = createEl('div', { className: 'cw-marker ' + kind });
        m.style.left = pct.toFixed(1) + '%';
        if (kind === 'boss') m.innerHTML = SVG_BOSS_CROWN;
        state.els.radarMarkers.appendChild(m);
        state.radarMarkerNodes.push(m);
      }
    }

    for (var k = 0; k < list.length; k++) {
      var en = list[k];
      var node = state.radarMarkerNodes[k];
      if (!en || !node) continue;
      var isDead = en.dead === true || en.alive === false || (typeof en.hp === 'number' && en.hp <= 0);
      node.classList.toggle('dead', isDead);
    }
  }

  function updateCoach(visible) {
    if (!state.els.coach) return;
    var isQuest = document.body.classList.contains('input-quest3');
    if (!visible || isQuest || state.coachDone) {
      state.els.coach.classList.remove('show');
      state.coachLastTick = 0;
      return;
    }

    var now = Date.now();
    if (state.coachLastTick > 0) {
      var delta = now - state.coachLastTick;
      if (delta > 0 && delta < 2000) state.coachElapsedMs += delta;
    }
    state.coachLastTick = now;

    if (state.coachElapsedMs >= COACH_MAX_MS) {
      state.coachDone = true;
      state.els.coach.classList.remove('show');
      return;
    }

    var next = null;
    var doneCount = 0;
    for (var i = 0; i < COACH_SEQUENCE.length; i++) {
      if (state.coachCompleted[COACH_SEQUENCE[i].id]) doneCount++;
      else if (!next) next = COACH_SEQUENCE[i];
    }

    if (!next) {
      state.coachDone = true;
      state.els.coach.classList.remove('show');
      return;
    }

    if (state.coachShownId !== next.id) {
      state.coachShownId = next.id;
      if (state.els.coachKey) state.els.coachKey.textContent = next.key;
      if (state.els.coachText) state.els.coachText.textContent = next.text;
    }
    if (state.els.coachStep) {
      state.els.coachStep.textContent = (doneCount + 1) + '/' + COACH_SEQUENCE.length;
    }
    state.els.coach.classList.add('show');
  }

  function update(data) {
    if (!state.initialized) ensureDom();
    data = data || {};

    var modalOpen = hasBlockingModal();
    var hideHud = state.titleOpen || modalOpen || !!data.paused || !!data.gameOver || !!data.inVr;

    /* 1. Stage Journey Radar */
    if (state.els.radar) {
      state.els.radar.classList.toggle('show', !hideHud);
      if (!hideHud) {
        var stageNum = data.stage !== undefined ? Number(data.stage) : 1;
        var stageName = data.stageName ? String(data.stageName) : 'Spring';
        var progPct = normalizePct(data.progress);
        var roundedProg = Math.round(progPct);
        var nextLabel = 'STAGE ' + stageNum + ' \u00B7 ' + stageName.toUpperCase();
        if (data.seasonColor && String(data.seasonColor) !== state.lastSeasonColor) {
          state.lastSeasonColor = String(data.seasonColor);
          state.els.radar.style.setProperty('--cw-season-color', state.lastSeasonColor);
        }
        if (state.els.radarLabel && nextLabel !== state.lastRadarLabel) {
          state.lastRadarLabel = nextLabel;
          state.els.radarLabel.textContent = nextLabel;
        }
        if (state.els.radarPct && roundedProg !== state.lastRadarPct) {
          state.lastRadarPct = roundedProg;
          state.els.radarPct.textContent = roundedProg + '%';
        }
        if (state.els.radarFill) {
          state.els.radarFill.style.width = progPct.toFixed(1) + '%';
        }
        if (state.els.radarHero) {
          state.els.radarHero.style.left = clamp(progPct, 1, 99).toFixed(1) + '%';
        }

        var pursuerActive = !!data.pursuerActive;
        var pursuerPct = pursuerActive ? clamp(normalizePct(data.pursuerProgress), 0, 100) : 0;
        if (state.els.radarDisaster) {
          state.els.radarDisaster.classList.toggle('active', pursuerActive);
          state.els.radarDisaster.style.width = (pursuerActive ? Math.max(4, pursuerPct) : 0).toFixed(1) + '%';
        }
        if (state.els.radarPursuerTag) {
          state.els.radarPursuerTag.classList.toggle('active', pursuerActive);
          var nextPursuerTag = pursuerActive && data.pursuerLabel
            ? String(data.pursuerLabel).toUpperCase()
            : 'HAZARD';
          if (nextPursuerTag !== state.lastPursuerTag) {
            state.lastPursuerTag = nextPursuerTag;
            state.els.radarPursuerTag.textContent = nextPursuerTag;
          }
        }

        updateRadarMarkers(data.enemies);
      }
    }

    /* 2. Dramatic Boss Health Bar (appears when active & within 65m) */
    var boss = data.boss;
    var showBoss = !hideHud && !!boss && boss.active !== false &&
      (typeof boss.hp === 'number' && boss.hp > 0) &&
      (typeof boss.maxHp === 'number' && boss.maxHp > 0) &&
      (boss.distance === undefined || boss.distance <= 65);

    if (state.els.boss) {
      state.els.boss.classList.toggle('show', showBoss);
      if (state.els.callouts) state.els.callouts.classList.toggle('with-boss', showBoss);

      if (showBoss) {
        var hpPct = clamp((boss.hp / boss.maxHp) * 100, 0, 100);
        var isEnraged = boss.phase === 2 || boss.enraged === true || hpPct <= 50;
        state.els.boss.classList.toggle('enraged', isEnraged);

        if (state.els.bossName) {
          var fallbackName = (data.stageName ? String(data.stageName).toUpperCase() + ' ' : '') + 'BOSS FORTRESS';
          var nextBossName = boss.name ? String(boss.name).toUpperCase() : fallbackName;
          if (nextBossName !== state.lastBossName) {
            state.lastBossName = nextBossName;
            state.els.bossName.textContent = nextBossName;
          }
        }
        if (state.els.bossPhase) {
          var nextBossPhase = boss.phaseLabel
            ? String(boss.phaseLabel).toUpperCase()
            : (isEnraged ? 'PHASE 2 \u00B7 ENRAGED' : 'PHASE 1 \u00B7 SHIELDED');
          if (nextBossPhase !== state.lastBossPhase) {
            state.lastBossPhase = nextBossPhase;
            state.els.bossPhase.textContent = nextBossPhase;
          }
        }
        if (state.els.bossFill) {
          state.els.bossFill.style.width = hpPct.toFixed(1) + '%';
        }
        if (state.els.bossLag && Math.abs(hpPct - state.bossLastHpPct) > 0.05) {
          if (hpPct > state.bossLastHpPct) {
            /* Heal or fresh boss: snap lag bar up immediately */
            state.els.bossLag.style.transition = 'none';
            state.els.bossLag.style.width = hpPct.toFixed(1) + '%';
            void state.els.bossLag.offsetWidth;
            state.els.bossLag.style.transition = '';
          } else {
            state.els.bossLag.style.width = hpPct.toFixed(1) + '%';
          }
          state.bossLastHpPct = hpPct;
        }
        if (state.els.bossHpNums) {
          var nextHpText = Math.max(0, Math.ceil(boss.hp)) + ' / ' + Math.ceil(boss.maxHp);
          if (nextHpText !== state.lastBossHpText) {
            state.lastBossHpText = nextHpText;
            state.els.bossHpNums.textContent = nextHpText;
          }
        }
        if (state.els.bossDist) {
          var nextDistText = typeof boss.distance === 'number'
            ? Math.max(0, Math.round(boss.distance)) + 'm'
            : '';
          if (nextDistText !== state.lastBossDistText) {
            state.lastBossDistText = nextDistText;
            state.els.bossDist.textContent = nextDistText;
          }
        }
      } else {
        state.bossLastHpPct = 100;
      }
    }

    /* 3. Overdrive / Battle Fever Bar */
    if (state.els.fever) {
      var showFever = !hideHud;
      state.els.fever.classList.toggle('show', showFever);
      if (showFever) {
        var feverVal = Number(data.fever || 0);
        if (!isFinite(feverVal)) feverVal = 0;
        var feverPct = data.overdrive ? 100 : normalizePct(feverVal);
        var roundedFever = Math.round(feverPct);
        var isOverdrive = !!data.overdrive;

        state.els.fever.classList.toggle('overdrive', isOverdrive);
        state.els.fever.classList.toggle('idle', !isOverdrive && feverPct < 1);
        if (state.els.feverFill) {
          state.els.feverFill.style.width = feverPct.toFixed(1) + '%';
        }
        if (state.els.feverPct && roundedFever !== state.lastFeverPct) {
          state.lastFeverPct = roundedFever;
          state.els.feverPct.textContent = roundedFever + '%';
        }
        if (state.els.feverLabel) {
          var nextFeverLabel = isOverdrive
            ? '\u2605 OVERDRIVE \u2014 RAPID FIRE! \u2605'
            : 'BATTLE FEVER';
          if (nextFeverLabel !== state.lastFeverLabel) {
            state.lastFeverLabel = nextFeverLabel;
            state.els.feverLabel.textContent = nextFeverLabel;
          }
        }
      }
    }

    /* 4. Contextual Controls Coach */
    updateCoach(!hideHud);
  }

  function notifyAction(actionName) {
    if (!actionName) return;
    var key = String(actionName).toLowerCase();
    state.coachCompleted[key] = true;
    if (state.initialized && !state.titleOpen && !hasBlockingModal()) {
      updateCoach(true);
    }
  }

  function showCallout(text, kind) {
    if (!state.initialized) ensureDom();
    if (!text || !state.els.callouts) return;

    var k = String(kind || 'default').toLowerCase().replace(/[^a-z0-9_-]/g, '');
    if (k !== 'crit' && k !== 'dodge' && k !== 'overdrive' && k !== 'stage' && k !== 'breach') {
      k = 'default';
    }

    /* Cap visible callouts to prevent clutter during rapid crits */
    while (state.els.callouts.children.length >= MAX_CALLOUTS) {
      state.els.callouts.removeChild(state.els.callouts.firstChild);
    }

    var el = createEl('div', {
      className: 'cw-callout kind-' + k,
      text: String(text)
    });

    state.els.callouts.appendChild(el);
    var cleaned = false;
    function cleanup() {
      if (cleaned) return;
      cleaned = true;
      if (el.parentNode) el.parentNode.removeChild(el);
    }
    el.addEventListener('animationend', cleanup);
    setTimeout(cleanup, 1600);
  }

  var CastleUI = {
    init: init,
    showTitle: showTitle,
    hideTitle: hideTitle,
    isTitleOpen: isTitleOpen,
    update: update,
    notifyAction: notifyAction,
    showCallout: showCallout
  };

  global.CastleUI = CastleUI;
})(typeof window !== 'undefined' ? window : globalThis);
