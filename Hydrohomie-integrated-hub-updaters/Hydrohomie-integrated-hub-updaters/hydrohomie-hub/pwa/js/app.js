/* HydroHomie resident app: UI, routing, sounds, GPS, SOS. */
(function () {
  'use strict';
  var B = window.HHBackend, Core = window.HHCore;
  var $ = function (s, el) { return (el || document).querySelector(s); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var store = {
    get: function (k) { try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : null; } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* ignore */ } }
  };

  // ---------- settings ----------
  var settings = Object.assign({ theme: 'auto', sound: true, siren: true, vibrate: true, server: 'auto' }, store.get('hh_settings'));
  function saveSettings() { store.set('hh_settings', settings); }

  // ---------- icons ----------
  function ic(p) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + p + '</svg>'; }
  var I = {
    drop: ic('<path d="M12 2.7c-3.5 4-6 7-6 10.3a6 6 0 0 0 12 0c0-3.3-2.5-6.3-6-10.3z"/>'),
    user: ic('<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>'),
    lock: ic('<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>'),
    map: ic('<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14"/>'),
    bell: ic('<path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>'),
    home: ic('<path d="M3 11l9-7 9 7M5 10v10h14V10"/>'),
    help: ic('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.5"/><path d="M5.6 5.6l3.9 3.9M14.5 14.5l3.9 3.9M18.4 5.6l-3.9 3.9M9.5 14.5l-3.9 3.9"/>'),
    alert: ic('<path d="M12 3 2 21h20L12 3zM12 10v5M12 18h.01"/>'),
    check: ic('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    back: ic('<path d="M15 5l-7 7 7 7"/>'),
    plus: ic('<path d="M12 5v14M5 12h14"/>'),
    minus: ic('<path d="M5 12h14"/>'),
    locate: ic('<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>'),
    pin: ic('<path d="M12 21s7-6.2 7-11.5A7 7 0 0 0 5 9.5C5 14.8 12 21 12 21z"/><circle cx="12" cy="9.5" r="2.5"/>'),
    nav: ic('<path d="M3 11l18-8-8 18-2-8-8-2z"/>'),
    speaker: ic('<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7"/><path d="M19 6a9 9 0 0 1 0 12"/>'),
    phone: ic('<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z"/>'),
    gear: ic('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>')
  };

  // ---------- helpers ----------
  function fmtDist(m) {
    if (m >= 1000) return (m / 1000).toFixed(1) + ' km';
    return (m >= 100 ? Math.round(m / 10) * 10 : Math.round(m)) + ' m';
  }
  function ago(iso) {
    var s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
    if (s < 45) return 'just now';
    if (s < 3600) return Math.round(s / 60) + ' min ago';
    if (s < 86400) return Math.round(s / 3600) + ' h ago';
    if (s < 172800) return 'Yesterday';
    return new Date(iso).toLocaleDateString();
  }
  function vib(p) { if (settings.vibrate && navigator.vibrate) { try { navigator.vibrate(p); } catch (e) { /* ignore */ } } }
  var gmaps = function (a, b) { return 'https://www.google.com/maps/dir/?api=1&origin=' + a.lat + ',' + a.lng + '&destination=' + b.lat + ',' + b.lng + '&travelmode=walking'; };

  // ---------- sound ----------
  // Phones only allow sound after the person has touched the app once in this session ("unlock").
  // Until then we show a banner, and any alarm that arrives is held and starts on the first tap.
  var Sound = {
    alert: new Audio('sounds/alert.wav'), alarm: new Audio('sounds/alarm.wav'), ready: false, busy: false, sirenTimer: null, wantAlarm: false, wantAlert: false,
    init: function () {
      this.alarm.loop = true; this.alarm.volume = 1; this.alert.volume = 1;
      this.alert.preload = 'auto'; this.alarm.preload = 'auto';
      var self = this, once = function () { self.unlock(); };
      ['pointerdown', 'touchstart', 'keydown', 'click'].forEach(function (e) { document.addEventListener(e, once, { passive: true, capture: true }); });
    },
    unlock: function () {
      if (this.ready || this.busy) return;
      this.busy = true;
      var self = this, left = 2;
      function done(okay) {
        if (!okay) { self.busy = false; return; }
        if (--left > 0) return;
        self.busy = false; self.ready = true; updateSoundBar();
        if (self.wantAlarm) { self.wantAlarm = false; self.playAlarm().catch(function () {}); }
        else if (self.wantAlert) { self.wantAlert = false; self.playAlert(); }
      }
      [this.alert, this.alarm].forEach(function (a) {
        a.muted = true;
        var p = a.play();
        if (p && p.then) p.then(function () { a.pause(); a.currentTime = 0; a.muted = false; done(true); }).catch(function () { a.muted = false; done(false); });
        else { a.muted = false; done(true); }
      });
    },
    playAlert: function () {
      if (!settings.sound) return;
      if (!this.ready) { this.wantAlert = true; updateSoundBar(); }
      try { this.alert.muted = false; this.alert.currentTime = 0; var p = this.alert.play(); if (p && p.catch) p.catch(function () { Sound.wantAlert = true; updateSoundBar(); }); } catch (e) { /* ignore */ }
    },
    playAlarm: function () {
      var self = this;
      try {
        this.alarm.muted = false; this.alarm.currentTime = 0; this.alarm.volume = 1;
        var p = this.alarm.play();
        return (p && p.catch ? p : Promise.resolve()).catch(function (e) { self.wantAlarm = true; updateSoundBar(); throw e; });
      } catch (e) { this.wantAlarm = true; updateSoundBar(); return Promise.reject(e); }
    },
    stopAlarm: function () { this.wantAlarm = false; try { this.alarm.pause(); this.alarm.currentTime = 0; } catch (e) { /* ignore */ } clearTimeout(this.sirenTimer); }
  };
  function updateSoundBar() {
    var el = document.getElementById('soundbar'); if (!el) return;
    var show = !Sound.ready && !!B.user && settings.sound !== false;
    el.classList.toggle('hidden', !show);
  }

  // ---------- theme ----------
  function applyTheme() {
    var dark = settings.theme === 'dark' || (settings.theme === 'auto' && window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    var m = document.querySelector('meta[name=theme-color]'); if (m) m.setAttribute('content', dark ? '#0B1629' : '#2F7BFF');
    if (mapView) mapView.invalidate();
  }
  if (window.matchMedia) matchMedia('(prefers-color-scheme: dark)').addEventListener && matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);

  // ---------- toast / modal ----------
  function lvl(s, d) { return (s.level == null || !isFinite(s.level)) ? '\u2014' : s.level.toFixed(d == null ? 1 : d) + ' m'; }
  function toast(msg, kind, ms) {
    var el = document.createElement('div');
    el.className = 'toast ' + (kind || ''); el.textContent = msg; el.setAttribute('role', 'status');
    var box = $('#toasts');
    while (box.children.length >= 2) box.removeChild(box.firstChild);
    box.appendChild(el);
    setTimeout(function () { el.remove(); }, ms || 3800);
  }
  function modal(o) {
    return new Promise(function (resolve) {
      var ov = document.createElement('div'); ov.className = 'scrim';
      ov.innerHTML = '<div class="dlg" role="dialog" aria-modal="true"><h2>' + esc(o.title) + '</h2><p>' + esc(o.body || '') + '</p>' +
        '<button class="btn ' + (o.danger ? 'danger' : 'primary') + '" data-r="1">' + esc(o.ok || 'OK') + '</button>' +
        (o.cancel === false ? '' : '<button class="btn outline" data-r="0">' + esc(o.cancel || 'Cancel') + '</button>') + '</div>';
      ov.addEventListener('click', function (e) {
        var b = e.target.closest('[data-r]'); if (!b && e.target !== ov) return;
        ov.remove(); resolve(b ? b.dataset.r === '1' : false);
      });
      $('#app').appendChild(ov);
    });
  }

  // ---------- state ----------
  var me = { lat: Core.CENTER.lat, lng: Core.CENTER.lng, accuracy: null, source: 'default' };
  var manualLoc = store.get('hh_manual') || null; if (manualLoc) me = { lat: manualLoc.lat, lng: manualLoc.lng, accuracy: null, source: 'manual' };
  var ui = { alertFilter: 'all', centerFilter: 'near', sosKind: '', sosOther: '', pick: false, locDismissed: false, notifDismissed: false, locError: '' };
  var messageRows = [], messageDraft = '', messageError = '', messageLoading = false, messageLastFetch = 0, messageRevision = 0;
  var activeSos = null, activeSosStatus = null, pendingSos = null, pendingTimer = null, sending = false, retryingSos = false;
  var mapView = null, watchId = null, lastRouteKey = '', installEvt = null, wakeLock = null, sosLocTimer = null;
  var readIds = new Set(store.get('hh_read') || []);
  var readSince = store.get('hh_read_since'); if (!readSince) { readSince = Date.now(); store.set('hh_read_since', readSince); }
  function isUnread(a) { return !readIds.has(a.id) && new Date(a.ts).getTime() >= readSince - 1500; }
  function unreadCount() { return B.state.alerts.filter(isUnread).length; }
  function markRead(ids) { ids.forEach(function (i) { readIds.add(i); }); store.set('hh_read', Array.from(readIds).slice(-300)); }
  function refreshResidentMessages(force) {
    if (B.mode !== 'server' || !B.token || messageLoading) return Promise.resolve();
    if (!force && Date.now() - messageLastFetch < 8000) return Promise.resolve();
    messageLoading = true; messageLastFetch = Date.now();
    var revision = messageRevision;
    return B.getMessages().then(function (data) {
      var fetched = data.messages || [];
      if (revision !== messageRevision) {
        var ids = {};
        fetched.forEach(function (item) { ids[item.id] = true; });
        messageRows.forEach(function (item) { if (!ids[item.id]) fetched.push(item); });
        fetched.sort(function (a, b) { return new Date(a.createdAt) - new Date(b.createdAt); });
      }
      messageRows = fetched; messageError = '';
    }).catch(function (error) {
      messageError = error.message || 'Could not load messages.';
    }).then(function () {
      messageLoading = false;
      if (parseRoute().name === 'messages') render(true);
    });
  }
  function canSendSos() { return B.mode === 'demo' || !!(B.user && B.user.verified); }
  function sosChoiceReady() { return !!ui.sosKind && (ui.sosKind !== 'Other' || !!ui.sosOther.trim()); }
  function sosControlHtml() {
    if (!canSendSos()) {
      return '<div class="warnline">Your account needs verification by barangay staff before SOS can be sent. If this is urgent, call 911 now.</div>';
    }
    if (!sosChoiceReady()) return '';
    return '<div class="sosbtn" id="sosbtn"><div class="halo"></div><div class="halo b"></div>' +
      '<svg viewBox="0 0 240 240"><circle cx="120" cy="120" r="112" fill="none" stroke="var(--danger-bg)" stroke-width="8"/><circle id="ring" cx="120" cy="120" r="112" fill="none" stroke="var(--danger-ink)" stroke-width="8" stroke-linecap="round" stroke-dasharray="703.7" stroke-dashoffset="703.7"/></svg>' +
      '<button type="button" id="sosHold" aria-label="SOS. Press and hold for 3 seconds to send a call for help"><b>SOS</b><span>Press and hold 3 sec</span></button></div>' +
      '<button class="btn outline" data-act="sos-confirm" title="Use this if you cannot press and hold">Tap to send</button>';
  }
  function updateSosControl() {
    var host = $('#sos-control');
    if (!host) return;
    host.innerHTML = sosControlHtml();
    if ($('#sosHold')) bindHold();
  }

  function sensorsRanked() {
    var order = { danger: 0, rising: 1, normal: 2 };
    return B.state.sensors.slice().sort(function (a, b) {
      return (order[a.status] - order[b.status]) || (Core.distToPath(me, a.path) - Core.distToPath(me, b.path));
    });
  }
  function rankCenters() {
    return B.state.centers.map(function (c) {
      var d = Core.haversine(me, c);
      return { c: c, d: d, walk: Math.max(1, Math.round(d * 1.3 / 80)), crosses: Core.routeCrossesFlood(me, c, B.state.sensors), full: c.occupied >= c.capacity, open: c.open };
    }).sort(function (a, b) { return a.d - b.d; });
  }
  function bestCenter() {
    var r = rankCenters();
    return r.find(function (x) { return x.open && !x.full && !x.crosses; }) || r.find(function (x) { return x.open && !x.full; }) || r[0];
  }

  // ---------- location ----------
  function setPos(p) {
    me = { lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy, source: 'gps' };
    ui.locError = ''; onLocation();
  }
  function startGps() {
    if (manualLoc) return;
    if (!navigator.geolocation) { ui.locError = 'This device has no GPS support.'; return; }
    if (watchId != null) return;
    try {
      watchId = navigator.geolocation.watchPosition(function (p) { if (!manualLoc) setPos(p); }, function (err) {
        watchId = null;
        ui.locError = !window.isSecureContext ? 'GPS needs a secure (HTTPS) connection.' : (err.code === 1 ? 'Location permission is off.' : 'Could not get your location.');
        refreshMapUI();
      }, { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
    } catch (e) { ui.locError = 'Could not start GPS.'; }
  }
  function freshPos() {
    return new Promise(function (res) {
      if (!navigator.geolocation || manualLoc) return res(me);
      navigator.geolocation.getCurrentPosition(function (p) { setPos(p); res(me); }, function () { res(me); }, { enableHighAccuracy: true, timeout: 4000, maximumAge: 3000 });
    });
  }
  function onLocation() {
    refreshMapUI();
    var r = parseRoute().name;
    if (r === 'centers' || r === 'sensor' || r === 'help') render(true);
  }

  // ---------- notifications / wake lock ----------
  function sysNotify(title, body, tag, url, urgent) {
    if (!('Notification' in window) || Notification.permission !== 'granted') return;
    if (!document.hidden && !urgent) return;
    var opts = { body: body, icon: 'icons/icon-192.png', badge: 'icons/favicon.png', tag: tag, vibrate: [400, 200, 400], requireInteraction: !!urgent, data: { url: url || './#/alerts' } };
    if (navigator.serviceWorker && navigator.serviceWorker.ready) {
      navigator.serviceWorker.ready.then(function (r) { return r.showNotification(title, opts); }).catch(function () { try { new Notification(title, opts); } catch (e) { /* ignore */ } });
    } else { try { new Notification(title, opts); } catch (e) { /* ignore */ } }
  }
  function requestNotif() {
    if (!('Notification' in window)) { toast('This browser cannot show notifications.', 'warn'); return Promise.resolve('unsupported'); }
    return Notification.requestPermission().then(function (p) { if (p === 'granted') toast('Notifications on.', 'ok'); return p; });
  }
  function wake() { try { if ('wakeLock' in navigator && !wakeLock) navigator.wakeLock.request('screen').then(function (l) { wakeLock = l; l.addEventListener('release', function () { wakeLock = null; }); }).catch(function () {}); } catch (e) { /* ignore */ } }
  function unwake() { try { if (wakeLock) wakeLock.release(); } catch (e) { /* ignore */ } wakeLock = null; }
  document.addEventListener('visibilitychange', function () { if (!document.hidden && activeSos) wake(); });

  // ---------- map host ----------
  function buildShell() {
    var sb = document.createElement('button');
    sb.id = 'soundbar'; sb.type = 'button'; sb.className = 'hidden';
    sb.innerHTML = I.speaker + '<span>Tap here to turn on alert sounds</span>';
    sb.addEventListener('click', function () { Sound.unlock(); setTimeout(function () { if (Sound.ready) { Sound.alert.muted = false; Sound.playAlert(); toast('Sounds are on.', 'ok'); } }, 250); });
    $('#app').appendChild(sb);
    $('#screen').innerHTML =
      '<section id="v-map" class="view hidden">' +
        '<div id="mapHost"></div>' +
        '<div class="ov topbar"><div class="pill"><span class="logo">' + I.drop + '</span>HydroHomie</div>' +
        '<a class="roundbtn" id="bellbtn" href="#/alerts" aria-label="Notifications">' + I.bell + '<span class="dot hidden" id="belldot"></span></a></div>' +
        '<div class="ov status" id="mstatus"></div>' +
        '<div class="ov legend"><div><i style="background:#DC2626"></i>Flooded road</div><div><i style="background:#D97706"></i>Water rising</div><div><i style="background:#15803D"></i>Evacuation center</div></div>' +
        '<div class="ov ctrls"><a class="roundbtn sos" href="#/help" aria-label="Call for help">SOS</a>' +
        '<button class="roundbtn" data-act="zoom" data-d="1" aria-label="Zoom in">' + I.plus + '</button>' +
        '<button class="roundbtn" data-act="zoom" data-d="-1" aria-label="Zoom out">' + I.minus + '</button>' +
        '<button class="roundbtn blue" data-act="locate" aria-label="Center on my location">' + I.locate + '</button></div>' +
        '<div class="ov" id="mbanner" style="left:0;right:0;top:0"></div>' +
        '<div class="mapnote hidden" id="mnote">Offline map: street tiles need internet</div>' +
        '<div class="ov sheet" id="msheet"></div>' +
      '</section><section id="v-page" class="view hidden"></section>';
  }
  function ensureMap() {
    if (mapView) return;
    mapView = HHMap.create($('#mapHost'), {
      center: Core.CENTER, icons: { drop: I.drop, home: I.home, alert: I.alert }, esc: esc,
      onSelect: function (s) { if (s.type === 'sensor') go('sensor/' + s.id); else go('centers'); }
    });
    mapView.onPick(null);
    $('#mnote').classList.toggle('hidden', mapView.kind !== 'svg');
  }
  function sheetHtml() {
    if (activeSos) {
      return '<div class="row" style="justify-content:space-between"><span class="badge danger">' + I.alert + ' SOS active</span><span class="muted" style="font-size:12px">' + ago(activeSos.createdAt) + '</span></div>' +
        '<div><h2>Your call for help is active</h2><p>' + esc(sosStatusText(activeSos.status)) + '</p></div><a class="btn danger" href="#/sos">Open help status</a>';
    }
    var w = sensorsRanked()[0];
    if (w && w.status !== 'normal') {
      var d = Core.distToPath(me, w.path), danger = w.status === 'danger';
      return '<div class="row" style="justify-content:space-between"><span class="badge ' + (danger ? 'danger' : 'warn') + '">' + I.alert + (danger ? ' Flood alert' : ' Water rising') + '</span><span class="muted" style="font-size:12px">' + ago(w.updatedAt) + '</span></div>' +
        '<div><h2>' + esc(w.name) + (danger ? ' is flooded' : ' is filling up') + '</h2><p>Sensor ' + esc(w.id) + ' reads ' + lvl(w) + '. The ' + (danger ? 'flooded' : 'affected') + ' road is about ' + fmtDist(d) + ' from you.' + (danger ? ' Avoid the area.' : '') + '</p></div>' +
        '<div class="row"><a class="btn primary" href="#/sensor/' + esc(w.id) + '">Evacuation route</a><a class="btn outline" href="#/sensor/' + esc(w.id) + '">View details</a></div>';
    }
    return '<div class="row" style="justify-content:space-between"><span class="badge ok">' + I.check + ' All clear</span><span class="muted" style="font-size:12px">' + B.state.sensors.length + ' sensors</span></div>' +
      '<div><h2>No flooding detected nearby</h2><p>All water level sensors in your area report normal levels. You will be alerted here and by sound if that changes.</p></div>' +
      '<a class="btn outline" href="#/centers">Find evacuation centers</a>';
  }
  function bannerHtml() {
    if (ui.pick) return '<div class="banner" style="margin-top:0;top:calc(160px + var(--safe-t));position:absolute;left:16px;right:16px"><div class="grow"><b>Tap the map where you are</b><br><span class="muted">This sets your position for alerts and SOS.</span></div><button class="btn sm outline" data-act="pick-cancel">Cancel</button></div>';
    if (me.source === 'default' && !ui.locDismissed) {
      return '<div class="banner" style="margin-top:0;top:calc(160px + var(--safe-t));position:absolute;left:16px;right:16px;flex-direction:column;align-items:stretch"><div><b>Your location is not set</b><br><span class="muted">' + esc(ui.locError || 'Showing NHA, Kauswagan until GPS is on.') + '</span></div>' +
        '<div class="row"><button class="btn sm primary" data-act="gps">Use GPS</button><button class="btn sm outline" data-act="pick">Pick on map</button><button class="btn sm outline" data-act="dismiss-loc" aria-label="Dismiss">Later</button></div></div>';
    }
    return '';
  }
  function refreshMapUI() {
    if (!$('#msheet')) return;
    var online = B.online, s = B.state.sensors;
    $('#mstatus').className = 'ov status' + (online ? '' : ' off');
    $('#mstatus').className = 'ov status' + (online && B.mode !== 'demo' ? '' : ' off');
    $('#mstatus').innerHTML = '<i></i>' + (B.mode === 'demo' ? 'DEMO MODE · not connected to server' : online ? 'NHA, Kauswagan · ' + s.length + ' sensors live' : 'Offline · reconnecting…');
    var n = unreadCount(), dot = $('#belldot'); dot.textContent = n; dot.classList.toggle('hidden', n === 0);
    $('#msheet').innerHTML = sheetHtml();
    $('#mbanner').innerHTML = bannerHtml();
    $('#mnote').style.bottom = ($('#msheet').offsetHeight + 24) + 'px';
    var navDot = $('#navdot'); if (navDot) { navDot.textContent = n; navDot.classList.toggle('hidden', n === 0); }
    if (mapView) mapView.update({ me: me, sensors: B.state.sensors, centers: B.state.centers, sos: activeSos });
  }

  // ---------- pages ----------
  function sosStatusText(st) {
    return { sent: 'Request sent. Waiting for the monitoring team.', received: 'The monitoring team received your request and can see your location.',
      dispatched: 'Rescuers are on the way to your location.', arrived: 'Rescuers have arrived.' }[st] || st;
  }
  function modeLabel() { return B.mode === 'demo' ? 'Demo mode · sensors simulated on this phone' : 'Monitoring hub · ' + (B.base || location.host); }
  function liveLabel() {
    if (B.mode === 'demo') return 'DEMO MODE: this phone is NOT connected to your monitoring server. Alerts from the admin console will not appear here.';
    var s = B.lastSync ? Math.max(0, Math.round((Date.now() - B.lastSync) / 1000)) : null;
    return (B.online ? 'Live updates working' : 'Cannot reach the server') + (s != null ? ' · last update ' + s + ' s ago' : '') + ' · via ' + (B.transport === 'stream' ? 'live stream' : 'polling');
  }
  function fieldHtml(id, label, type, ph, icon, extra) {
    return '<div class="field"><label for="' + id + '">' + label + '</label><div class="' + (icon ? 'inwrap' : '') + '">' + (icon || '') +
      '<input id="' + id + '" name="' + id + '" class="input" type="' + type + '" placeholder="' + ph + '" ' + (extra || '') + '></div></div>';
  }
  var pages = {
    login: function () {
      return '<div class="auth"><div class="authcard"><div class="brand"><div class="logo">' + I.drop + '</div><h1>HydroHomie</h1><p>Water Level Monitoring System</p></div>' +
        '<form data-form="login" class="stack" novalidate>' +
        fieldHtml('u', 'Username', 'text', 'Enter username', I.user, 'autocomplete="username" autocapitalize="none" autocorrect="off"') +
        fieldHtml('p', 'Password', 'password', 'Enter password', I.lock, 'autocomplete="current-password"') +
        '<div id="formerr" role="alert"></div><button class="btn primary" type="submit">Sign In</button></form>' +
        (B.mode === 'demo' ? '<button class="btn outline" data-act="demo-login">Try the demo account</button>' : '') +
        '<a href="#" data-act="forgot" style="text-align:center;font-size:14px;text-decoration:none;padding:6px">Forgot password?</a>' +
        '<div class="foot" style="border-top:1px solid var(--line);padding-top:14px">New resident? <a href="#/signup" style="font-weight:600;text-decoration:none">Create account</a></div></div>' +
        '<div class="modechip">' + esc(modeLabel()) + '</div><p class="foot">© 2026 HydroHomie. All rights reserved.</p></div>';
    },
    signup: function () {
      return '<div class="auth"><div class="authcard"><div class="row"><div class="logo" style="margin:0;width:48px;height:48px">' + I.drop + '</div><div><h1 style="font-size:22px">Create account</h1><p class="muted" style="font-size:13px">Resident sign-up · HydroHomie</p></div></div>' +
        '<form data-form="signup" class="stack" novalidate>' +
        fieldHtml('name', 'Full name', 'text', 'Enter your full name', '', 'autocomplete="name"') +
        fieldHtml('username', 'Username', 'text', 'Choose a username', '', 'autocomplete="username" autocapitalize="none"') +
        fieldHtml('phone', 'Mobile number', 'tel', '09XX XXX XXXX', '', 'autocomplete="tel"') +
        '<div class="field"><label for="address">Home area</label><div class="inwrap">' + I.pin + '<input id="address" name="address" class="input" value="NHA, Kauswagan, Cagayan de Oro City" autocomplete="street-address"></div></div>' +
        fieldHtml('emergency', 'Emergency contact number', 'tel', 'Family member or neighbor', '', '') +
        fieldHtml('password', 'Password (8+ characters)', 'password', 'Create a password', '', 'autocomplete="new-password"') +
        '<label class="check"><input type="checkbox" name="loc" checked>Share my location for flood alerts and call for help</label>' +
        '<label class="check"><input type="checkbox" name="push" checked>Send me alerts from water level sensors</label>' +
        '<div id="formerr" role="alert"></div><button class="btn primary" type="submit">Create account</button></form>' +
        '<div class="foot">Already have an account? <a href="#/login" style="font-weight:600;text-decoration:none">Sign in</a></div></div></div>';
    },
    alerts: function () {
      var f = ui.alertFilter, list = B.state.alerts.filter(function (a) {
        return f === 'all' || (f === 'flood' && (a.level === 'danger' || a.level === 'warning')) || (f === 'updates' && (a.level === 'clear' || a.level === 'info'));
      });
      var newer = list.filter(isUnread), older = list.filter(function (a) { return !isUnread(a); });
      function item(a) {
        var k = { danger: ['danger', I.alert], warning: ['warn', I.drop], clear: ['ok', I.check], info: ['info', I.bell] }[a.level] || ['info', I.bell];
        var href = a.sensorId ? '#/sensor/' + esc(a.sensorId) : '#/map';
        return '<a class="alert ' + (isUnread(a) ? '' : 'read') + '" href="' + href + '" data-act="read" data-id="' + esc(a.id) + '"><div class="ico ' + k[0] + '">' + k[1] + '</div><div class="grow"><div class="row" style="justify-content:space-between;gap:8px"><span class="t">' + esc(a.title) + '</span>' + (isUnread(a) ? '<span class="unread"></span>' : '') + '</div><div class="b">' + esc(a.body) + '</div><div class="m">' + ago(a.ts) + (a.sensorId ? ' · Sensor ' + esc(a.sensorId) : '') + '</div></div></a>';
      }
      var chips = [['all', 'All'], ['flood', 'Flood'], ['updates', 'Updates']].map(function (c) { return '<button class="chip ' + (f === c[0] ? 'on' : '') + '" data-act="afilter" data-v="' + c[0] + '">' + c[1] + '</button>'; }).join('');
      return '<div class="page stack"><div class="row" style="justify-content:space-between"><h1>Notifications</h1><button class="flat" style="color:var(--link)" data-act="read-all">Mark all read</button></div><div class="chips">' + chips + '</div>' +
        (newer.length ? '<div class="sechead">NEW</div>' + newer.map(item).join('') : '') +
        (older.length ? '<div class="sechead">EARLIER</div>' + older.map(item).join('') : '') +
        (!list.length ? '<div class="card muted" style="text-align:center;padding:30px">No notifications yet.</div>' : '') + '</div>';
    },
    centers: function () {
      var f = ui.centerFilter, list = rankCenters();
      if (f === 'open') list = list.filter(function (x) { return x.open; });
      if (f === 'space') list = list.filter(function (x) { return x.open && !x.full; });
      var best = bestCenter();
      var chips = [['near', 'Nearest'], ['open', 'Open now'], ['space', 'Has space']].map(function (c) { return '<button class="chip ' + (f === c[0] ? 'on' : '') + '" data-act="cfilter" data-v="' + c[0] + '">' + c[1] + '</button>'; }).join('');
      return '<div class="page stack"><div><h1>Evacuation centers</h1><div class="sub">' + I.pin.replace('<svg', '<svg width="16" height="16"') + ' NHA, Kauswagan, Cagayan de Oro City</div></div><div class="chips">' + chips + '</div>' +
        list.map(function (x) {
          var c = x.c, pct = Math.min(100, Math.round(c.occupied / c.capacity * 100)), col = pct < 60 ? '#16A34A' : (pct < 90 ? '#D97706' : '#DC2626');
          var isBest = best && best.c.id === c.id && !x.full && x.open;
          return '<div class="card" style="' + (isBest ? 'border:1.5px solid var(--ok-line)' : '') + '"><div class="row"><div class="ico sq ' + (x.open && !x.full ? 'ok' : 'danger') + '">' + I.home + '</div><div class="grow"><b style="font-size:15px">' + esc(c.name) + '</b><div class="muted" style="font-size:13px">' + fmtDist(x.d) + ' · ~' + x.walk + ' min walk</div></div><span class="badge ' + (!x.open ? 'warn' : x.full ? 'danger' : 'ok') + '">' + (!x.open ? 'Closed' : x.full ? 'Full' : 'Open') + '</span></div>' +
            (isBest ? '<div class="okline">Nearest safe option' + (x.crosses ? '' : ' · route avoids flooded roads') + '</div>' : '') +
            (x.crosses && x.open && !x.full ? '<div class="warnline">Straight route crosses a flooded road. Use another center.</div>' : '') +
            '<div class="row" style="margin-top:10px"><div class="grow"><div class="row" style="justify-content:space-between;font-size:12px" ><span class="muted">Occupancy</span><span class="muted">' + c.occupied + ' / ' + c.capacity + '</span></div><div class="bar" style="margin-top:4px"><i style="width:' + pct + '%;background:' + col + '"></i></div></div>' +
            (x.open && !x.full ? '<a class="btn sm ' + (isBest ? 'primary' : 'outline') + '" href="' + gmaps(me, c) + '" target="_blank" rel="noopener">Directions</a>' : '<span class="btn sm outline" style="opacity:.6">No space</span>') + '</div></div>';
        }).join('') + (!list.length ? '<div class="card muted" style="text-align:center;padding:30px">No centers match.</div>' : '') +
        '<p class="muted" style="font-size:12px;line-height:1.5">Distances are straight-line estimates. Directions open in Google Maps.</p></div>';
    },
    sensor: function (id) {
      var s = B.state.sensors.find(function (x) { return x.id === id; });
      if (!s) return '<div class="page stack"><a class="btn outline" href="#/map">Back to map</a><div class="card">Sensor not found.</div></div>';
      var d = Core.distToPath(me, s.path), cls = s.online === false ? 'warn' : (s.status === 'danger' ? 'danger' : (s.status === 'rising' ? 'warn' : 'ok'));
      var tips = s.status === 'danger' ? ['Avoid ' + esc(s.name) + ' and other low-lying roads.', 'Move valuables and documents to higher ground.', 'Go to the nearest open evacuation center shown below.'] :
        (s.status === 'rising' ? ['Stay alert and keep your phone charged.', 'Put documents and valuables in a waterproof bag.', 'Know where your nearest evacuation center is.'] : ['Water level is normal. No action needed.']);
      var bc = bestCenter(), stale = (Date.now() - new Date(s.updatedAt).getTime()) > 15 * 60000;
      var pos = s.level == null ? (s.status === 'danger' ? 90 : s.status === 'rising' ? 55 : 15) : Math.min(100, Math.max(0, s.level / 1.6 * 100));
      return '<div class="hero"><button class="roundbtn" data-act="back" aria-label="Back">' + I.back + '</button></div><div class="page stack" style="padding-top:6px">' +
        '<div class="row" style="align-items:flex-start;justify-content:space-between"><div><h1 style="font-size:22px">' + esc(s.name) + (s.status === 'danger' ? ' is flooded' : '') + '</h1><div class="sub">Sensor ' + esc(s.id) + ' · updated ' + ago(s.updatedAt) + '</div></div><span class="badge ' + cls + '">' + (s.online === false ? 'Sensor offline' : s.status === 'danger' ? 'Danger' : s.status === 'rising' ? 'Rising' : 'Normal') + '</span></div>' +
        (stale ? '<div class="tip">No reading for over 15 minutes. The sensor may be offline.</div>' : '') +
        '<div class="stats"><div class="stat ' + (s.status === 'danger' ? 'danger' : s.status === 'rising' ? 'warn' : '') + '"><span>Water level</span><b>' + lvl(s) + '</b></div><div class="stat"><span>From you</span><b>' + fmtDist(d) + '</b></div><div class="stat"><span>Trend</span><b>' + ({ rising: 'Rising', falling: 'Falling', steady: 'Steady' }[s.trend] || 'Steady') + '</b></div></div>' +
        '<div><div class="gauge"><i style="left:' + pos + '%"></i></div><div class="gl"><span>Normal</span><span>Rising</span><span>Danger</span></div></div>' +
        '<div class="tips">' + tips.map(function (t) { return '<div>' + t + '</div>'; }).join('') + '</div>' +
        (bc ? '<div class="card safe"><div class="row"><div class="ico sq ok" style="background:var(--ok);color:#fff">' + I.home + '</div><div class="grow"><b style="font-size:15px">' + esc(bc.c.name) + '</b><div class="muted" style="font-size:13px">' + (bc.open && !bc.full ? 'Open now' : 'Check status') + (bc.crosses ? ' · route may cross flooding' : ' · avoids the flooded road') + '</div></div><div style="text-align:right"><b style="color:var(--ok-ink)">' + fmtDist(bc.d) + '</b><div class="muted" style="font-size:12px">~' + bc.walk + ' min walk</div></div></div></div>' +
          '<a class="btn primary" href="' + gmaps(me, bc.c) + '" target="_blank" rel="noopener">' + I.nav.replace('<svg', '<svg width="20" height="20"') + ' Start navigation</a>' : '') +
        '<button class="btn outline" data-act="show-on-map" data-lat="' + s.lat + '" data-lng="' + s.lng + '">Show on map</button></div>';
    },
    help: function () {
      var kinds = ['Trapped', 'Need evacuation', 'Medical help', 'Other'];
      var src = { gps: 'GPS' + (me.accuracy ? ' · accuracy ±' + Math.round(me.accuracy) + ' m' : ''), manual: 'Set manually on the map', 'default': 'Not set (using NHA, Kauswagan)' }[me.source];
      return '<div class="page stack"><div><h1>Call for help</h1><p class="muted" style="font-size:14px;line-height:1.5;margin-top:6px">Sends your exact location to the HydroHomie monitoring team so rescuers can find you.</p></div>' +
        '<div><div style="font-size:13px;font-weight:600;color:var(--text2)">First, choose what is happening:</div><div class="chips" style="margin-top:8px">' + kinds.map(function (k) { return '<button type="button" class="chip sos ' + (ui.sosKind === k ? 'on' : '') + '" data-act="kind" data-v="' + k + '" aria-pressed="' + (ui.sosKind === k) + '">' + k + '</button>'; }).join('') + '</div></div>' +
        (ui.sosKind === 'Other' ? '<div class="field"><label for="sos-other">Tell us what happened</label><input id="sos-other" class="input" type="text" maxlength="300" autocomplete="off" placeholder="Briefly describe your emergency" value="' + esc(ui.sosOther) + '" aria-required="true"></div>' : '') +
        '<div id="sos-control">' + sosControlHtml() + '</div>' +
        '<div class="card"><div class="row" style="align-items:flex-start"><div class="ico info">' + I.pin + '</div><div class="grow"><b style="font-size:14px">Your live location will be shared</b><div style="font-size:13px;margin-top:2px;color:var(--text2)">' + esc(B.user ? (B.user.address || 'NHA, Kauswagan, Cagayan de Oro City') : '') + '</div><div class="muted" style="font-size:12px;margin-top:4px">' + esc(src) + (B.user && B.user.emergencyContact ? ' · your emergency contact is on file' : '') + '</div></div></div></div>' +
        '<div class="row"><a class="btn dangerline" href="tel:911">' + I.phone.replace('<svg', '<svg width="20" height="20"') + ' Call 911</a></div>' +
        '<p class="muted" style="font-size:12px;line-height:1.5">If you can, also call emergency services. This app sends your location to your local monitoring team; response time depends on them.</p></div>';
    },
    sos: function () {
      var r = activeSos, steps = [['sent', 'Request sent', 'Your location was sent'], ['received', 'Monitoring team received it', 'Your exact location shows on their dashboard'], ['dispatched', 'Rescuers dispatched', 'On the way to your location'], ['arrived', 'Rescuers arrive', 'Your phone sounds an alarm so they can find you']];
      var idx = r ? steps.findIndex(function (s) { return s[0] === r.status; }) : -1;
      return '<div class="page stack"><div class="row" style="justify-content:space-between"><div><h1>' + (pendingSos && !r ? 'Saved on this phone' : 'Help is on the way') + '</h1><div class="sub">' + esc(pendingSos && !r ? 'Not sent yet. Waiting to reconnect to the monitoring hub.' : 'The monitoring team can see your live location.') + '</div></div><span class="badge danger">' + (pendingSos && !r ? 'NOT SENT' : 'SOS active') + '</span></div>' +
        '<div class="card"><div class="tl">' + steps.map(function (s, i) {
          var cls = i <= idx ? 'done' : (i === idx + 1 ? 'now' : '');
          return '<div class="s ' + cls + '"><div class="col"><div class="dot">' + (cls === 'done' ? I.check : '') + '</div>' + (i < 3 ? '<div class="line"></div>' : '') + '</div><div><b>' + s[1] + '</b><small>' + s[2] + '</small></div></div>';
        }).join('') + '</div></div>' +
        (pendingSos && !r ? '<div class="card"><b>Not received by the response team</b><p class="muted" style="font-size:13px;line-height:1.5">This request is saved on this phone and will retry when the hub is reachable. If you need help now, call 911 or your local emergency number.</p></div>' : '') +
        (r ? '<div class="card"><div class="muted" style="font-size:12px">Location shared</div><b style="font-size:14px">' + r.lat.toFixed(5) + ', ' + r.lng.toFixed(5) + '</b><div class="muted" style="font-size:12px">' + esc(r.kind) + (r.accuracy ? ' · ±' + Math.round(r.accuracy) + ' m' : '') + '</div></div>' : '') +
        '<div class="tip">Stay where you are if it is safe. Keep your phone charged and the volume up.</div>' +
        (r ? '<button class="btn outline" data-act="sos-update-loc">Update my location</button>' : '') +
        '<a class="btn dangerline" href="tel:911">Call 911</a>' +
        '<button class="btn outline" data-act="sos-cancel">' + (pendingSos && !r ? 'Delete unsent request' : 'Cancel request') + '</button></div>';
    },
    messages: function () {
      if (B.mode !== 'server') {
        return '<div class="page stack"><h1>Message the admin</h1><div class="card"><p class="muted" style="line-height:1.5">Connect to the monitoring hub to send or receive messages. Demo messages are not delivered to staff.</p><a class="btn primary" href="#/profile">Connection settings</a></div></div>';
      }
      var thread = messageRows.map(function (m) {
        var staff = m.sender === 'staff';
        return '<div class="card" style="max-width:90%;align-self:' + (staff ? 'flex-start' : 'flex-end') + ';background:' + (staff ? 'var(--surface)' : 'var(--blue-soft)') + '">' +
          '<b style="font-size:12px">' + (staff ? 'HydroHomie team' : 'You') + '</b><div style="font-size:14px;white-space:pre-wrap;overflow-wrap:anywhere;margin-top:4px">' + esc(m.body) + '</div>' +
          '<div class="muted" style="font-size:11px;margin-top:5px">' + esc(ago(m.createdAt)) + '</div></div>';
      }).join('');
      return '<div class="page stack"><div><h1>Message the admin</h1><p class="muted" style="font-size:13px;line-height:1.5;margin-top:5px">Ask a question or send a non-urgent inquiry. This inbox is checked by the monitoring team; for emergencies call 911 and use the SOS page.</p></div>' +
        '<div class="stack" style="gap:8px;max-height:48vh;overflow:auto" aria-live="polite">' +
        (thread || '<div class="card muted" style="text-align:center">No messages yet. Send a message below to start a conversation.</div>') + '</div>' +
        (messageError ? '<div class="err" role="alert">' + esc(messageError) + '</div>' : '') +
        (!B.online ? '<div class="warnline">Messages need an internet connection and are not saved offline.</div>' : '') +
        '<form data-form="resident-message" class="stack"><div class="field"><label for="resident-message-body">Your message</label><textarea id="resident-message-body" name="body" class="input" rows="3" maxlength="1000" required placeholder="Type your question here">' + esc(messageDraft) + '</textarea></div><div id="formerr" role="alert"></div>' +
        '<button class="btn primary" type="submit" ' + (!B.online ? 'disabled' : '') + '>Send message</button></form></div>';
    },
    profile: function () {
      var u = B.user || {}, th = settings.theme;
      function sw(k, label, hint) { return '<label class="sw"><span>' + label + (hint ? '<br><small class="muted">' + hint + '</small>' : '') + '</span><input type="checkbox" data-act="toggle" data-k="' + k + '" ' + (settings[k] ? 'checked' : '') + '></label>'; }
      var perm = ('Notification' in window) ? Notification.permission : 'unsupported';
      var demo = '';
      if (B.mode === 'demo') {
        demo = '<div class="lbl">DEMO CONTROLS</div><div class="card stack"><p class="muted" style="font-size:13px;line-height:1.5">Simulate the IoT water sensors. Crossing 0.5 m raises a warning; 1.0 m raises a danger alert with the siren.</p>' +
          B.state.sensors.map(function (s) { return '<div><div class="row" style="justify-content:space-between;font-size:13px"><b>' + esc(s.name) + ' <span class="muted">(' + esc(s.id) + ')</span></b><span id="lv-' + esc(s.id) + '" style="font-weight:700">' + lvl(s, 2) + ' · ' + s.status + '</span></div><input class="range" type="range" min="0" max="2" step="0.05" value="' + s.level + '" data-act="demo-level" data-id="' + esc(s.id) + '" aria-label="Water level ' + esc(s.name) + '"></div>'; }).join('') +
          '<div class="row"><button class="btn sm primary" data-act="demo-flood" style="flex:1">Run flood simulation</button><button class="btn sm outline" data-act="demo-reset" style="flex:1">Reset</button></div>' +
          sw('demoAuto', 'Auto-progress my SOS', 'Received → dispatched → arrived (25 s)') +
          '<button class="btn sm outline" data-act="demo-arrive" style="width:100%">Rescuers arrive now</button></div>';
      }
      return '<div class="page stack"><h1>Profile</h1>' +
        '<div class="card row"><div class="logo" style="margin:0;width:48px;height:48px">' + I.user + '</div><div class="grow"><b>' + esc(u.name || 'Resident') + '</b><div class="muted" style="font-size:13px">' + esc(u.phone || '') + ' · @' + esc(u.username || '') + '</div><div class="muted" style="font-size:12px">' + esc(u.address || '') + '</div></div></div>' +
        '<a class="btn outline" href="#/messages">Message the admin</a>' +
        '<div class="lbl">APPEARANCE</div><div class="seg" role="group" aria-label="Theme">' + [['auto', 'Auto'], ['light', 'Light'], ['dark', 'Dark']].map(function (t) { return '<button class="' + (th === t[0] ? 'on' : '') + '" data-act="theme" data-v="' + t[0] + '">' + t[1] + '</button>'; }).join('') + '</div>' +
        '<div class="lbl">ALERTS AND SOUNDS</div><div class="card">' + sw('sound', 'Alert sound', 'Chime when a new alert arrives') + sw('siren', 'Siren for flood danger', 'Loud alarm until you silence it') + sw('vibrate', 'Vibration') +
        '<div class="row" style="margin-top:6px"><button class="btn sm outline" style="flex:1" data-act="test-alert">' + I.speaker.replace('<svg', '<svg width="18" height="18"') + ' Test alert</button><button class="btn sm outline" style="flex:1" data-act="test-alarm">' + I.alert.replace('<svg', '<svg width="18" height="18"') + ' Test alarm</button></div>' +
        (perm !== 'granted' ? '<button class="btn sm primary" style="width:100%;margin-top:10px" data-act="notif" ' + (perm === 'denied' || perm === 'unsupported' ? 'disabled' : '') + '>' + (perm === 'denied' ? 'Notifications blocked in browser settings' : 'Turn on notifications') + '</button>' : '<div class="okline" style="margin-top:10px">Notifications are on</div>') + '</div>' +
        '<div class="lbl">LOCATION</div><div class="card stack"><div style="font-size:13px">' + esc({ gps: 'Using GPS' + (me.accuracy ? ' (±' + Math.round(me.accuracy) + ' m)' : ''), manual: 'Set manually on the map', 'default': 'Not set' }[me.source]) + (ui.locError ? '<br><span style="color:var(--danger-ink)">' + esc(ui.locError) + '</span>' : '') + '</div><div class="row"><button class="btn sm outline" style="flex:1" data-act="gps">Use GPS</button><button class="btn sm outline" style="flex:1" data-act="pick">Pick on map</button></div></div>' +
        '<div class="lbl">CONNECTION</div><div class="card stack"><div style="font-size:13px">' + esc(modeLabel()) + '</div><div style="font-size:13px;font-weight:600;color:' + (B.mode === 'demo' || !B.online ? 'var(--danger-ink)' : 'var(--ok-ink)') + '">' + esc(liveLabel()) + '</div><div class="field"><label for="srv">Monitoring server address</label><input id="srv" class="input" placeholder="Leave empty to auto-detect" value="' + esc(settings.server === 'auto' || settings.server === 'demo' ? '' : settings.server) + '" autocapitalize="none" autocorrect="off"></div><div class="row"><button class="btn sm primary" style="flex:1" data-act="apply-server">Connect</button><button class="btn sm outline" style="flex:1" data-act="use-demo">Use demo mode</button></div></div>' +
        demo +
        '<div class="lbl">INSTALL</div><div class="card stack"><p style="font-size:13px;line-height:1.5;color:var(--text2)">Android Chrome: menu ⋮ → Install app. iPhone Safari: Share → Add to Home Screen.</p>' + (installEvt ? '<button class="btn sm primary" data-act="install">Install HydroHomie</button>' : '') + '</div>' +
        '<button class="btn dangerline" data-act="logout">Sign out</button><p class="muted" style="text-align:center;font-size:12px">HydroHomie 1.0 · ' + (window.isSecureContext ? 'secure connection' : 'not HTTPS: GPS and install are limited') + '</p></div>';
    }
  };

  // ---------- routing ----------
  function parseRoute() {
    var h = location.hash.replace(/^#\/?/, '');
    var parts = h.split('/');
    return { name: parts[0] || 'map', arg: parts[1] ? decodeURIComponent(parts[1]) : null };
  }
  function go(r) { location.hash = '#/' + r; }
  var NAV = [['map', 'Map', I.map], ['alerts', 'Alerts', I.bell], ['centers', 'Centers', I.home], ['help', 'Help', I.help], ['profile', 'Profile', I.user]];
  function render(soft) {
    var r = parseRoute(), authPages = { login: 1, signup: 1 };
    if (!B.user && !authPages[r.name]) return go('login');
    if (B.user && authPages[r.name]) return go('map');
    if (!pages[r.name] && r.name !== 'map') return go('map');
    if (r.name === 'help' && (activeSos || pendingSos)) return go('sos');
    if (r.name === 'sos' && !activeSos && !pendingSos) return go('help');
    var isMap = r.name === 'map', navOn = !authPages[r.name] && r.name !== 'sensor';
    var navEl = $('#nav'); navEl.classList.toggle('hidden', !navOn);
    var cur = r.name === 'sos' ? 'help' : r.name;
    navEl.innerHTML = NAV.map(function (n) { return '<a href="#/' + n[0] + '" class="' + (cur === n[0] ? 'on' : '') + (n[0] === 'help' ? ' help' : '') + '" ' + (cur === n[0] ? 'aria-current="page"' : '') + '>' + n[2] + n[1] + (n[0] === 'alerts' ? '<span class="dot hidden" id="navdot"></span>' : '') + '</a>'; }).join('');
    $('#v-map').classList.toggle('hidden', !isMap); $('#v-map').classList.toggle('has-nav', navOn);
    var pg = $('#v-page'); pg.classList.toggle('hidden', isMap); pg.classList.toggle('has-nav', navOn);
    var key = r.name + '/' + (r.arg || '');
    if (isMap) { ensureMap(); setTimeout(function () { mapView.invalidate(); }, 50); refreshMapUI(); }
    else {
      var top = pg.scrollTop, focusId = document.activeElement && document.activeElement.id;
      pg.innerHTML = pages[r.name](r.arg);
      pg.scrollTop = (soft === true && key === lastRouteKey) ? top : 0;
      if (focusId && soft === true) { var f = document.getElementById(focusId); if (f && f.focus) f.focus(); }
      if (r.name === 'help') bindHold();
      if (r.name === 'messages') refreshResidentMessages(false);
      if (r.name === 'alerts') { /* items are marked read on tap */ }
      refreshBadgeOnly();
    }
    lastRouteKey = key;
    updateSoundBar();
  }
  function refreshBadgeOnly() { var n = unreadCount(), d = $('#navdot'); if (d) { d.textContent = n; d.classList.toggle('hidden', n === 0); } }

  // ---------- SOS hold button ----------
  var holdStart = 0, holdRaf = 0, HOLD_MS = 3000, RING = 703.7;
  function bindHold() {
    var b = $('#sosHold'), ring = $('#ring'); if (!b) return;
    function tick() {
      var p = Math.min(1, (performance.now() - holdStart) / HOLD_MS);
      ring.setAttribute('stroke-dashoffset', String(RING * (1 - p)));
      if (p >= 1) { stop(true); return; }
      holdRaf = requestAnimationFrame(tick);
    }
    function start(e) { if (e) e.preventDefault(); if (holdStart) return; Sound.unlock(); holdStart = performance.now(); vib(30); tick(); }
    function stop(done) {
      cancelAnimationFrame(holdRaf); var wasHolding = !!holdStart; holdStart = 0;
      if (ring) ring.setAttribute('stroke-dashoffset', String(RING));
      if (done === true && wasHolding) sendSosFlow();
    }
    b.addEventListener('pointerdown', start);
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (t) { b.addEventListener(t, function () { stop(false); }); });
    b.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    b.addEventListener('keydown', function (e) { if ((e.key === 'Enter' || e.key === ' ') && !e.repeat) start(e); });
    b.addEventListener('keyup', function (e) { if (e.key === 'Enter' || e.key === ' ') stop(false); });
  }
  function sendSosFlow() {
    if (sending || activeSos) return;
    if (!canSendSos()) { toast('Your account needs verification before sending SOS. Call 911 if urgent.', 'warn', 6000); return; }
    if (!sosChoiceReady()) { toast('Choose your emergency first.', 'warn'); return; }
    sending = true; vib([200, 100, 200]); Sound.unlock(); toast('Sending SOS…', 'danger');
    freshPos().then(function (pos) {
      var payload = { kind: ui.sosKind, note: ui.sosKind === 'Other' ? ui.sosOther.trim() : '',
        lat: pos.lat, lng: pos.lng, accuracy: pos.accuracy, locationSource: pos.source };
      return B.sendSos(payload).then(function (rec) { pendingSos = null; onSos(rec); go('sos'); })
        .catch(function (e) {
          console.warn('SOS send failed', e);
          if (e.status && e.status < 500 && e.status !== 429) {
            toast('The hub rejected this request: ' + e.message, 'danger', 6000);
            return;
          }
          pendingSos = payload;
          if (!savePendingSos()) {
            pendingSos = null;
            toast('No connection, and this phone could not save the request. Call 911 if urgent.', 'danger', 7000);
            return;
          }
          go('sos'); schedulePending();
          toast('Not sent yet. Saved on this phone; call 911 if urgent.', 'warn', 6000);
        });
    }).then(function () { sending = false; }, function () { sending = false; });
  }
  function savePendingSos() {
    if (pendingSos && B.mode === 'server' && B.user) {
      store.set('hh_pending_sos', { userId: B.user.id, payload: pendingSos });
      var saved = store.get('hh_pending_sos');
      return !!saved && saved.userId === B.user.id && JSON.stringify(saved.payload) === JSON.stringify(pendingSos);
    } else if (!pendingSos) {
      store.set('hh_pending_sos', null);
      return true;
    }
    return false;
  }
  function restorePendingSos() {
    var saved = store.get('hh_pending_sos');
    if (saved && saved.payload && B.user && saved.userId === B.user.id) {
      pendingSos = saved.payload;
      schedulePending(0);
    }
  }
  function schedulePending(delay) {
    clearTimeout(pendingTimer);
    pendingTimer = setTimeout(function () {
      if (!pendingSos || B.mode !== 'server' || !B.user || retryingSos) return;
      retryingSos = true;
      B.sendSos(pendingSos).then(function (rec) { pendingSos = null; savePendingSos(); onSos(rec); })
        .catch(function (e) {
          if (e.status === 401) { toast('Sign in again to send your saved request.', 'warn', 6000); return; }
          if (e.status && e.status < 500 && e.status !== 429) {
            pendingSos = null; savePendingSos();
            toast('The hub rejected the saved request: ' + e.message, 'danger', 7000);
            return;
          }
          schedulePending(e.status === 429 ? 60000 : 5000);
        })
        .then(function () { retryingSos = false; });
    }, delay == null ? 5000 : delay);
  }

  // ---------- overlays: rescuer + siren ----------
  function hideOverlay() { $('#overlay').innerHTML = ''; document.body.classList.remove('alarming'); }
  function setOverlay(kind, inner) {
    $('#overlay').innerHTML = '<div class="alarm flash ' + kind + '" role="alertdialog" aria-modal="true">' + inner + '</div>';
    document.body.classList.add('alarming'); $('#toasts').innerHTML = '';
  }
  function showRescuer() {
    vib([600, 200, 600, 200, 1000, 400]); wake();
    setOverlay('', '<span class="badge ok" style="height:34px;padding:0 14px;font-size:13px;background:#14391F;color:#86EFAC">' + I.check.replace('<svg', '<svg width="16" height="16"') + ' Rescuers have arrived</span>' +
      '<h1>Rescue team is here</h1><p>Your phone is sounding an alarm so the rescue team can find you. Stay where you are.</p>' +
      '<div class="wave"><i></i><i></i><i></i><b>' + I.speaker + '</b></div>' +
      '<div class="info"><b>Alarm is on at full volume</b>It repeats until you stop it. Your location is still shared with the monitoring team.<div id="alarmhint" style="margin-top:6px;color:#FCD34D"></div></div>' +
      '<div class="btns"><button class="btn ok" data-act="found">I\'ve been found. Stop alarm</button><button class="flat" data-act="alarm-silence-help">Silence alarm, I still need help</button></div>');
    Sound.playAlarm().catch(function () { var h = $('#alarmhint'); if (h) h.textContent = 'Tap anywhere on the screen to start the alarm sound.'; });
  }
  function showSiren(a, s) {
    vib([500, 200, 500, 200, 500, 200, 900]);
    clearTimeout(Sound.sirenTimer); Sound.sirenTimer = setTimeout(function () { Sound.stopAlarm(); }, 30000);
    var d = s ? Core.distToPath(me, s.path) : null;
    setOverlay('danger', '<span class="badge danger" style="height:34px;padding:0 14px;font-size:13px;background:#7F1D1D;color:#FECACA">' + I.alert.replace('<svg', '<svg width="16" height="16"') + ' FLOOD DANGER</span>' +
      '<h1>' + esc(s ? s.name + ' is flooded' : a.title) + '</h1><p>' + esc(a.body) + (d != null ? ' The flooded road is about ' + fmtDist(d) + ' from you.' : '') + '</p>' +
      '<div class="wave"><i></i><i></i><i></i><b>' + I.alert + '</b></div>' +
      '<div class="info" id="alarmhint" style="display:none;color:#FCD34D">Sound is blocked until you tap the screen once. Tap anywhere to start the siren.</div>' +
      '<div class="btns"><a class="btn primary" href="#/sensor/' + esc(s ? s.id : '') + '" data-act="siren-go">See evacuation route</a><button class="btn outline" style="background:transparent;color:#fff;border-color:#7F1D1D" data-act="siren-stop">Silence alarm</button></div>');
    Sound.playAlarm().catch(function () { var h = $('#alarmhint'); if (h) h.style.display = 'block'; });
  }

  // ---------- events from backend ----------
  function onAlert(a) {
    if (!B.user) return;
    refreshMapUI(); if (parseRoute().name === 'alerts') render(true);
    var lvl = a.level;
    toast(a.title, lvl === 'danger' ? 'danger' : lvl === 'warning' ? 'warn' : lvl === 'clear' ? 'ok' : '', 5000);
    if (lvl === 'danger' || lvl === 'warning' || lvl === 'info') { Sound.playAlert(); vib([300, 150, 300]); }
    if (lvl === 'danger' && settings.siren) {
      var s = B.state.sensors.find(function (x) { return x.id === a.sensorId; });
      if (!$('#overlay .alarm')) showSiren(a, s);
    }
    sysNotify(a.title, a.body, 'hh-' + (a.sensorId || a.id), a.sensorId ? './#/sensor/' + a.sensorId : './#/alerts', lvl === 'danger');
  }
  function onSensor() {
    refreshMapUI();
    var r = parseRoute(); if (r.name === 'sensor' || r.name === 'centers') render(true);
  }
  function onSos(r) {
    if (!B.user || (r.userId && r.userId !== B.user.id)) return;
    var prevStatus = activeSos ? activeSosStatus : null, done = r.status === 'resolved' || r.status === 'cancelled';
    activeSos = done ? null : r; activeSosStatus = r.status; // status kept separately: demo mode mutates the same object in place
    if (done) {
      pendingSos = null; savePendingSos(); clearTimeout(pendingTimer); Sound.stopAlarm(); hideOverlay(); unwake(); clearInterval(sosLocTimer);
      if (parseRoute().name === 'sos') go('map');
    } else {
      wake();
      clearInterval(sosLocTimer);
      sosLocTimer = setInterval(function () { if (activeSos && me.source === 'gps') B.updateSosLocation(activeSos.id, { lat: me.lat, lng: me.lng, accuracy: me.accuracy }); }, 15000);
      if (r.status === 'arrived' && prevStatus !== 'arrived') { showRescuer(); sysNotify('Rescuers have arrived', 'Your phone is sounding an alarm so they can find you.', 'hh-sos', './#/sos', true); }
      else if (prevStatus && prevStatus !== r.status) { toast(sosStatusText(r.status), 'ok', 5000); Sound.playAlert(); vib([200, 100, 200]); sysNotify('Help request update', sosStatusText(r.status), 'hh-sos', './#/sos', false); }
    }
    refreshMapUI(); var rn = parseRoute().name; if (rn === 'sos' || rn === 'help') render(true);
  }

  // ---------- delegated UI events ----------
  var actions = {
    forgot: function () { toast('Ask your barangay or HydroHomie administrator to reset your password.'); },
    back: function () { if (history.length > 1) history.back(); else go('map'); },
    'demo-login': function () {
      B.register({ name: 'Demo Resident', username: 'demo', phone: '09170000000', address: 'NHA, Kauswagan, Cagayan de Oro City', emergencyContact: '09171111111', password: 'demo123' })
        .catch(function () { return B.login('demo', 'demo123'); }).then(afterAuth).catch(function (e) { toast(e.message, 'danger'); });
    },
    zoom: function (t) { if (mapView) mapView.zoom(Number(t.dataset.d)); },
    locate: function () { if (mapView) { mapView.focus(me.lat, me.lng, 17); } startGps(); },
    gps: function () { manualLoc = null; store.set('hh_manual', null); ui.locError = ''; watchId = null; startGps(); if (me.source === 'manual') me.source = 'default'; toast('Looking for your location…'); refreshMapUI(); },
    pick: function () {
      ui.pick = true; if (parseRoute().name !== 'map') go('map');
      ensureMap(); mapView.onPick(function (p) { manualLoc = { lat: p.lat, lng: p.lng }; store.set('hh_manual', manualLoc); me = { lat: p.lat, lng: p.lng, accuracy: null, source: 'manual' }; ui.pick = false; mapView.onPick(null); toast('Location set.', 'ok'); refreshMapUI(); });
      refreshMapUI();
    },
    'pick-cancel': function () { ui.pick = false; if (mapView) mapView.onPick(null); refreshMapUI(); },
    'dismiss-loc': function () { ui.locDismissed = true; refreshMapUI(); },
    'show-on-map': function (t) { go('map'); setTimeout(function () { if (mapView) mapView.focus(Number(t.dataset.lat), Number(t.dataset.lng), 17); }, 120); },
    afilter: function (t) { ui.alertFilter = t.dataset.v; render(true); },
    cfilter: function (t) { ui.centerFilter = t.dataset.v; render(true); },
    read: function (t) { markRead([t.dataset.id]); },
    'read-all': function () { markRead(B.state.alerts.map(function (a) { return a.id; })); render(true); refreshMapUI(); },
    kind: function (t) {
      var choices = ['Trapped', 'Need evacuation', 'Medical help', 'Other'];
      if (choices.indexOf(t.dataset.v) < 0) return;
      ui.sosKind = t.dataset.v;
      if (ui.sosKind !== 'Other') ui.sosOther = '';
      render(true);
      bindHold();
    },
    'sos-confirm': function () { modal({ title: 'Send a call for help?', body: 'Your exact location will be sent to the monitoring team now.', ok: 'Send SOS', danger: true }).then(function (ok) { if (ok) sendSosFlow(); }); },
    'sos-cancel': function () {
      modal({ title: 'Cancel your request?', body: 'Only cancel if you no longer need help.', ok: 'Cancel request', cancel: 'Keep it active', danger: true }).then(function (ok) {
        if (!ok) return;
        if (!activeSos) { pendingSos = null; savePendingSos(); clearTimeout(pendingTimer); go('map'); return; }
        B.cancelSos(activeSos.id).then(function (r) { onSos(r || { status: 'cancelled', userId: B.user.id }); toast('Request cancelled.'); }).catch(function (e) { toast(e.message, 'danger'); });
      });
    },
    'sos-update-loc': function () { freshPos().then(function (p) { if (activeSos) B.updateSosLocation(activeSos.id, { lat: p.lat, lng: p.lng, accuracy: p.accuracy }); toast('Location updated.', 'ok'); }); },
    found: function () { Sound.stopAlarm(); hideOverlay(); if (activeSos) B.foundSos(activeSos.id).then(function (r) { onSos(r || { status: 'resolved', userId: B.user.id }); toast('Glad you are safe.', 'ok'); }).catch(function () { activeSos = null; refreshMapUI(); go('map'); }); },
    'alarm-silence-help': function () { Sound.stopAlarm(); hideOverlay(); go('sos'); },
    'siren-stop': function () { Sound.stopAlarm(); hideOverlay(); },
    'siren-go': function () { Sound.stopAlarm(); hideOverlay(); },
    theme: function (t) { settings.theme = t.dataset.v; saveSettings(); applyTheme(); render(true); },
    toggle: function (t) { if (t.dataset.k === 'demoAuto') { B.demo.setAuto(t.checked); return; } settings[t.dataset.k] = t.checked; saveSettings(); },
    'test-alert': function () { var s = settings.sound; settings.sound = true; Sound.unlock(); Sound.playAlert(); settings.sound = s; vib([300, 150, 300]); },
    'test-alarm': function () {
      Sound.unlock(); Sound.playAlarm().catch(function () { toast('Tap again to allow sound.', 'warn'); }); vib([500, 200, 500]);
      setOverlay('danger', '<h1>Alarm test</h1><p>This is the siren used for flood danger. It is loud on purpose.</p><div class="wave"><i></i><i></i><i></i><b>' + I.alert + '</b></div><div class="btns"><button class="btn primary" data-act="siren-stop">Stop alarm</button></div>');
      clearTimeout(Sound.sirenTimer); Sound.sirenTimer = setTimeout(function () { Sound.stopAlarm(); hideOverlay(); }, 8000);
    },
    notif: function () { requestNotif().then(function () { render(true); }); },
    'apply-server': function () { var v = ($('#srv').value || '').trim(); settings.server = v ? (/^https?:\/\//i.test(v) ? v : 'http://' + v) : 'auto'; saveSettings(); location.reload(); },
    'use-demo': function () { settings.server = 'demo'; saveSettings(); location.reload(); },
    install: function () { if (installEvt) { installEvt.prompt(); installEvt = null; } },
    logout: function () { modal({ title: 'Sign out?', body: '', ok: 'Sign out' }).then(function (ok) { if (!ok) return; B.logout(); messageRows = []; messageDraft = ''; messageError = ''; messageLastFetch = 0; messageRevision = 0; activeSos = null; Sound.stopAlarm(); unwake(); go('login'); }); },
    'demo-flood': function () { Sound.unlock(); B.demo.floodRun(); toast('Flood simulation started on Riverside Rd.'); },
    'demo-reset': function () { B.demo.reset(); render(true); },
    'demo-arrive': function () { Sound.unlock(); B.demo.arriveNow(); }
  };
  document.addEventListener('click', function (e) {
    var t = e.target.closest('[data-act]'); if (!t) return;
    var a = t.dataset.act;
    if (a === 'toggle' || a === 'demo-level') return; // handled on change/input
    if (actions[a]) { if (t.tagName === 'A' && a !== 'read' && a !== 'siren-go') e.preventDefault(); actions[a](t, e); }
  });
  document.addEventListener('change', function (e) { var t = e.target.closest('[data-act="toggle"]'); if (t) actions.toggle(t); });
  document.addEventListener('input', function (e) {
    var messageInput = e.target.closest('#resident-message-body');
    if (messageInput) { messageDraft = messageInput.value.slice(0, 1000); return; }
    var other = e.target.closest('#sos-other');
    if (other) {
      ui.sosOther = other.value.slice(0, 300);
      updateSosControl();
      return;
    }
    var t = e.target.closest('[data-act="demo-level"]'); if (!t) return;
    var v = Number(t.value); var l = document.getElementById('lv-' + t.dataset.id); if (l) l.textContent = v.toFixed(2) + ' m · ' + Core.statusFor(v);
    Sound.unlock(); B.demo.setLevel(t.dataset.id, v);
  });
  document.addEventListener('submit', function (e) {
    var f = e.target.closest('[data-form]'); if (!f) return; e.preventDefault();
    var err = f.querySelector('#formerr'), btn = f.querySelector('button[type=submit]');
    function fail(m) { err.innerHTML = '<div class="err">' + esc(m) + '</div>'; btn.disabled = false; }
    Sound.unlock(); btn.disabled = true; err.innerHTML = '';
    var g = function (n) { return (f.elements[n] ? f.elements[n].value : '').trim(); };
    if (f.dataset.form === 'resident-message') {
      var body = g('body');
      if (!body || body.length > 1000) return fail('Write a message of up to 1000 characters.');
      messageDraft = body;
      B.sendMessage({ body: body }).then(function (response) {
        messageRevision++;
        if (response.message) messageRows.push(response.message);
        messageDraft = ''; messageLastFetch = Date.now(); messageError = '';
        toast('Message sent to the monitoring team.', 'ok');
        render(true);
      }).catch(function (x) { messageError = x.message || 'Could not send your message.'; render(true); });
    } else if (f.dataset.form === 'login') {
      if (!g('u') || !f.elements.p.value) return fail('Enter your username and password.');
      B.login(g('u'), f.elements.p.value).then(afterAuth).catch(function (x) { fail(x.message || 'Could not sign in.'); });
    } else {
      if (!g('name') || !g('username') || !g('phone')) return fail('Name, username and mobile number are required.');
      if (f.elements.password.value.length < 8) return fail('Password must be at least 8 characters.');
      var wantPush = f.elements.push.checked, wantLoc = f.elements.loc.checked;
      var p = wantPush && 'Notification' in window && Notification.permission === 'default' ? Notification.requestPermission() : Promise.resolve();
      p.catch(function () {}).then(function () {
        return B.register({ name: g('name'), username: g('username'), phone: g('phone'), address: g('address'), emergencyContact: g('emergency'), password: f.elements.password.value });
      }).then(function (u) { if (wantLoc) startGps(); return afterAuth(u); }).catch(function (x) { fail(x.message || 'Could not create account.'); });
    }
  });

  function afterAuth() {
    messageRows = []; messageDraft = ''; messageError = ''; messageLastFetch = 0; messageRevision = 0;
    startGps();
    updateSoundBar();
    restorePendingSos();
    return B.activeSos().then(function (a) { if (a) onSos(a); }).catch(function () {}).then(function () {
      go('map'); render();
      if (B.user && B.user.verified === false) {
        toast('Account created. Barangay staff must verify it before SOS is available.', 'warn', 7000);
      } else {
        toast('Welcome, ' + (B.user && B.user.name ? B.user.name.split(' ')[0] : 'resident') + '.', 'ok');
      }
    });
  }

  // ---------- init ----------
  function init() {
    Sound.init(); applyTheme(); buildShell();
    if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) navigator.serviceWorker.register('sw.js').catch(function () {});
    window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); installEvt = e; });
    B.start(settings.server).then(function () {
      if (B.connectError) toast(B.connectError, 'warn', 6000);
      if (B.mode === 'demo') markRead(B.state.alerts.map(function (a) { return a.id; }));
      B.on('alert', onAlert); B.on('sensor', onSensor); B.on('sos', onSos);
      B.on('state', function () { refreshMapUI(); });
      B.on('conn', function (status) {
        refreshMapUI();
        if (status && status.online) { schedulePending(0); refreshResidentMessages(true); }
        if (parseRoute().name === 'messages') render(true);
      });
      B.on('signedout', function () { toast('You were signed out. Please sign in again.', 'warn'); location.hash = '#/login'; render(); });
      window.addEventListener('hashchange', function () { render(); });
      restorePendingSos();
      var after = B.user ? B.activeSos().catch(function () { return null; }) : Promise.resolve(null);
      return after.then(function (a) {
        if (B.user) startGps();
        render();
        if (a) onSos(a);
      });
    });
    setInterval(function () { var n = parseRoute().name; if (n === 'alerts' || n === 'sensor' || n === 'centers') render(true); else if (n === 'map') refreshMapUI(); }, 30000);
    setInterval(function () { if (parseRoute().name === 'messages') refreshResidentMessages(true); }, 10000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.HH = { B: B, go: go, Sound: Sound, get me() { return me; } }; // handy for debugging
})();
