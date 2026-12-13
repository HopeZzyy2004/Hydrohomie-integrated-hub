/* Help-request (SOS) alarm. Loaded on EVERY staff page, so an alarm rings wherever you are.
   Rings while any request is still "NEW" (not yet acknowledged). Sound depends on what the resident picked:
     Trapped       -> loud, urgent siren
     Medical help  -> two-tone alarm
     anything else -> the original three beeps
   If several are open, the most urgent sound plays. */
(function () {
  "use strict";
  var cfg = document.getElementById("hh-alarm");
  if (!cfg) { return; }
  var url = cfg.dataset.url, workerUrl = cfg.dataset.worker;
  var lockBar = document.getElementById("hh-alarm-lock");
  var pill = document.getElementById("hh-alarm-pill");
  var baseTitle = document.title;
  var ctx = null, bus = null, ringTimer = null, current = null, known = null, last = null, busy = false;
  var PRIORITY = { trapped: 3, medical: 2, other: 1 };

  function category(kind) {
    var k = String(kind || "").toLowerCase();
    if (k.indexOf("trap") >= 0) { return "trapped"; }
    if (k.indexOf("medical") >= 0) { return "medical"; }
    return "other";
  }

  function audio() {
    if (!ctx) {
      try {
        ctx = new (window.AudioContext || window.webkitAudioContext)();
        bus = ctx.createDynamicsCompressor();   // keeps loud sounds from distorting
        bus.connect(ctx.destination);
        ctx.onstatechange = showState;
      } catch (e) { ctx = null; }
    }
    return ctx;
  }
  function running() { return !!ctx && ctx.state === "running"; }

  function showState() {
    var ok = running();
    if (lockBar) { lockBar.hidden = ok; }
    if (pill) { pill.hidden = !ok; }
  }

  function unlock() {
    var c = audio();
    if (!c) { return; }
    var p = c.resume();
    var done = function () {
      showState();
      if (running()) {
        ["pointerdown", "keydown", "touchstart"].forEach(function (n) { document.removeEventListener(n, unlock, true); });
        if (current) { ring(); }
      }
    };
    if (p && p.then) { p.then(done, done); } else { done(); }
  }
  ["pointerdown", "keydown", "touchstart"].forEach(function (n) { document.addEventListener(n, unlock, true); });
  if (lockBar) { lockBar.addEventListener("click", unlock); }

  // ----- sounds -----
  function tone(type, freq, at, dur, gain, freqEnd) {
    var o = ctx.createOscillator(), g = ctx.createGain(), t0 = ctx.currentTime + at;
    o.type = type;
    o.frequency.setValueAtTime(freq, t0);
    if (freqEnd) { o.frequency.linearRampToValueAtTime(freqEnd, t0 + dur / 2); o.frequency.linearRampToValueAtTime(freq, t0 + dur); }
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(gain, t0 + 0.03);
    g.gain.setValueAtTime(gain, t0 + dur - 0.05);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(bus);
    o.start(t0); o.stop(t0 + dur + 0.02);
  }
  var SOUNDS = {
    other:   { every: 4000, play: function () { [0, 0.35, 0.7].forEach(function (t) { tone("square", 880, t, 0.3, 0.4); }); } },
    medical: { every: 3200, play: function () { for (var i = 0; i < 4; i++) { tone("square", i % 2 ? 770 : 960, i * 0.5, 0.46, 0.7); } } },
    trapped: { every: 3000, play: function () {
      for (var i = 0; i < 2; i++) {          // two rising-and-falling siren sweeps, full volume, two layers
        tone("sawtooth", 600, i * 1.2, 1.2, 1.0, 1300);
        tone("square", 600, i * 1.2, 1.2, 0.8, 1300);
      }
    } }
  };

  function ring() {
    if (!current) { return; }
    if (!running()) { showState(); return; }
    SOUNDS[current].play();
  }
  function stopRing() { if (ringTimer) { clearInterval(ringTimer); ringTimer = null; } current = null; }

  function update(items) {
    last = items;
    var fresh = items.filter(function (r) { return r.status === "sent"; });
    var top = null, newcomer = false;
    fresh.forEach(function (r) {
      var c = category(r.kind);
      if (!top || PRIORITY[c] > PRIORITY[top]) { top = c; }
      if (known && known.indexOf(r.id) < 0) { newcomer = true; }
    });
    known = items.map(function (r) { return r.id; });
    if (top !== current) {
      stopRing();
      if (top) { current = top; ring(); ringTimer = setInterval(ring, SOUNDS[top].every); }
    } else if (top && newcomer) {
      ring();                                   // another request of the same kind arrived: sound again now
    }
    document.title = (fresh.length ? "(" + fresh.length + " NEW SOS) " : "") + baseTitle;
    showState();
  }

  function poll() {
    if (busy) { return Promise.resolve(); }
    busy = true;
    return fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        var type = r.headers.get("content-type") || "";
        if (!r.ok || r.redirected || type.indexOf("json") < 0) { throw new Error("offline"); }
        return r.json();
      })
      .then(function (data) {
        update(data.requests);
        document.dispatchEvent(new CustomEvent("hh:sos", { detail: data.requests }));
      })
      .catch(function () { document.dispatchEvent(new CustomEvent("hh:sos-error")); })
      .then(function () { busy = false; });
  }

  window.HHAlarm = { pollNow: poll, last: function () { return last; } };

  audio();
  showState();
  poll();
  try {
    var w = new Worker(workerUrl);              // a worker is not slowed down in background tabs
    w.onmessage = poll;
    w.postMessage("start");
  } catch (e) { setInterval(poll, 3000); }
})();
