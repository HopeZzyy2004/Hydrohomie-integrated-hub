/*
 * Backend adapter for the HydroHomie resident app.
 *   - "server" mode talks to the HydroHomie monitoring server (REST + Server-Sent Events).
 *   - "demo" mode runs the same core logic inside the phone, so the app can be tested
 *     with no server at all (sensors are simulated from the Profile screen).
 * The UI only ever talks to this object.
 */
(function () {
  'use strict';
  var Core = window.HHCore;
  var CFG = window.HH_CONFIG || {};
  var P = (CFG.api || '/api').replace(/\/+$/, '');   // API prefix
  var STREAM = CFG.stream !== false;                  // live stream (SSE) available?
  var POLL_MS = CFG.pollMs || 2000;

  function store(key, val) {
    try {
      if (val === undefined) { var v = localStorage.getItem(key); return v ? JSON.parse(v) : null; }
      if (val === null) localStorage.removeItem(key); else localStorage.setItem(key, JSON.stringify(val));
    } catch (e) { /* storage unavailable */ }
    return null;
  }

  function emitter() {
    var l = {};
    return {
      on: function (t, f) { (l[t] = l[t] || []).push(f); },
      emit: function (t, d) { (l[t] || []).forEach(function (f) { try { f(d); } catch (e) { console.error(e); } }); }
    };
  }

  function create() {
    var ev = emitter();
    var B = {
      mode: 'demo', base: '', user: null, token: null, online: true, lastSync: 0, transport: 'none',
      cid: Math.random().toString(36).slice(2, 12),
      state: { sensors: [], centers: [], alerts: [], sos: [] },
      on: ev.on, emit: ev.emit
    };

    // ============ DEMO ============
    var core = null, sosTimers = [], demoAuto = true;

    function startDemo() {
      B.mode = 'demo'; B.online = true;
      core = Core.createCore();
      B.state = core.state;
      core.on('sensor', function (s) { ev.emit('sensor', s); });
      core.on('alert', function (a) { ev.emit('alert', a); });
      core.on('sos', function (r) { ev.emit('sos', r); });
      core.addAlert({ level: 'info', title: 'Welcome to HydroHomie', body: 'Demo mode: sensors are simulated. Use Profile → Demo controls to raise the water level.' });
      var users = store('hh_demo_users') || [];
      var tk = store('hh_demo_token');
      B.user = tk ? users.find(function (u) { return u.id === tk; }) || null : null;
      B.token = B.user ? B.user.id : null;
      ev.emit('conn', { online: true });
    }

    var demoApi = {
      login: function (username, password) {
        var users = store('hh_demo_users') || [];
        var id = String(username).trim().toLowerCase();
        var u = users.find(function (x) { return (x.username === id || x.phone === id) && x.password === password; });
        if (!u) return Promise.reject(new Error('Wrong username or password'));
        store('hh_demo_token', u.id); B.user = u; B.token = u.id; return Promise.resolve(u);
      },
      register: function (d) {
        var users = store('hh_demo_users') || [];
        var username = String(d.username || '').trim().toLowerCase();
        if (users.some(function (x) { return x.username === username; })) return Promise.reject(new Error('Username already taken'));
        var u = { id: 'u_' + Math.random().toString(36).slice(2, 10), username: username, name: d.name, phone: d.phone,
          address: d.address, emergencyContact: d.emergencyContact, password: d.password };
        users.push(u); store('hh_demo_users', users); store('hh_demo_token', u.id);
        B.user = u; B.token = u.id; return Promise.resolve(u);
      },
      logout: function () { store('hh_demo_token', null); B.user = null; B.token = null; },
      sendSos: function (p) {
        var rec = core.createSos({ userId: B.user.id, name: B.user.name, phone: B.user.phone, emergencyContact: B.user.emergencyContact,
          address: B.user.address, kind: p.kind, note: p.note, lat: p.lat, lng: p.lng, accuracy: p.accuracy, locationSource: p.locationSource });
        if (demoAuto) {
          sosTimers.push(setTimeout(function () { core.setSosStatus(rec.id, 'received', 'demo-admin'); }, 2000));
          sosTimers.push(setTimeout(function () { core.setSosStatus(rec.id, 'dispatched', 'demo-admin'); }, 7000));
          sosTimers.push(setTimeout(function () { core.setSosStatus(rec.id, 'arrived', 'demo-admin'); }, 25000));
        }
        return Promise.resolve(rec);
      },
      updateSosLocation: function (id, loc) { core.updateSosLocation(id, loc); return Promise.resolve(); },
      cancelSos: function (id) { clearSosTimers(); return Promise.resolve(core.setSosStatus(id, 'cancelled', 'resident')); },
      foundSos: function (id) { clearSosTimers(); return Promise.resolve(core.setSosStatus(id, 'resolved', 'resident')); },
      activeSos: function () {
        return Promise.resolve(core.state.sos.find(function (s) { return B.user && s.userId === B.user.id && ['resolved', 'cancelled'].indexOf(s.status) < 0; }) || null);
      },
      getMessages: function () { return Promise.reject(new Error('Messages require a connection to the monitoring hub.')); },
      sendMessage: function () { return Promise.reject(new Error('Messages require a connection to the monitoring hub.')); }
    };
    function clearSosTimers() { sosTimers.forEach(clearTimeout); sosTimers = []; }

    // demo-only controls
    B.demo = {
      setLevel: function (id, lvl) { if (core) core.setLevel(id, lvl); },
      arriveNow: function () {
        var r = core && core.state.sos.find(function (s) { return ['sent', 'received', 'dispatched'].indexOf(s.status) >= 0; });
        if (r) { clearSosTimers(); core.setSosStatus(r.id, 'arrived', 'demo-admin'); }
      },
      setAuto: function (v) { demoAuto = !!v; },
      floodRun: function () {
        var lvl = 0.3, id = 'HH-03', t = setInterval(function () {
          lvl += 0.08; core.setLevel(id, lvl);
          if (lvl >= 1.35) { clearInterval(t); }
        }, 900);
      },
      reset: function () { core.state.sensors.forEach(function (s) { core.setLevel(s.id, 0.25); }); }
    };

    // ============ SERVER ============
    var es = null;

    function startServer(base) {
      B.mode = 'server'; B.base = base.replace(/\/+$/, '');
      B.token = store('hh_token');
      B.user = B.token ? store('hh_user') : null;
      return http('GET', P + '/state').then(function (st) {
        B.state = { sensors: st.sensors, centers: st.centers, alerts: st.alerts, sos: [] };
        store('hh_state', B.state);
        st.alerts.forEach(function (a) { seen[a.id] = 1; });
        B.online = true; B.lastSync = Date.now();
        if (B.token) {
          return http('GET', P + '/me').then(function (me) {
            B.user = me.user; B.lastSos = me.activeSos || null; store('hh_user', B.user);
          }).catch(function () { B.token = null; B.user = null; store('hh_token', null); store('hh_user', null); });
        }
      }).then(function () { connectEvents(); startPolling(); });
    }

    function startOffline(base) {
      B.mode = 'server'; B.base = base.replace(/\/+$/, '');
      B.token = store('hh_token');
      B.user = B.token ? store('hh_user') : null;
      B.state = store('hh_state') || { sensors: [], centers: [], alerts: [], sos: [] };
      B.online = false; B.transport = 'none';
      ev.emit('conn', { online: false });
      startPolling();
    }

    // ---- polling backup: works even if the live stream is blocked, buffered, or dropped by a sleeping phone ----
    var seen = {}, pollTimer = null, syncing = false;
    function sosKey(r) { return r ? r.id + ':' + r.status : ''; }
    function sync() {
      if (B.mode !== 'server' || syncing) return Promise.resolve();
      syncing = true;
      return http('GET', P + '/state').then(function (st) {
        var wasOffline = !B.online; B.online = true; B.lastSync = Date.now();
        if (wasOffline) ev.emit('conn', { online: true });
        if (st.me && st.me.user) { B.user = st.me.user; store('hh_user', B.user); }
        var now = Date.now();
        st.alerts.filter(function (a) { return !seen[a.id]; }).reverse().forEach(function (a) {
          seen[a.id] = 1; B.state.alerts.unshift(a);
          if (now - new Date(a.ts).getTime() < 10 * 60000) { B.transport = 'poll'; ev.emit('alert', a); } // very old ones are added silently
        });
        st.sensors.forEach(function (s) {
          var i = B.state.sensors.findIndex(function (x) { return x.id === s.id; });
          var old = B.state.sensors[i];
          if (!old || old.updatedAt !== s.updatedAt || old.level !== s.level) { if (i >= 0) B.state.sensors[i] = s; else B.state.sensors.push(s); ev.emit('sensor', s); }
        });
        if (JSON.stringify(st.centers) !== JSON.stringify(B.state.centers)) { B.state.centers = st.centers; ev.emit('state'); }
        store('hh_state', { sensors: st.sensors, centers: st.centers, alerts: st.alerts, sos: [] });
        if (!B.token) return;
        // The hub puts "me" inside /state (one request). The older Node server needs a second call.
        var meReq = st.me !== undefined ? Promise.resolve(st.me) : http('GET', P + '/me');
        return meReq.catch(function (e) {
          if (e.status !== 401) throw e;
          B.token = null; B.user = null; B.lastSos = null; store('hh_token', null); store('hh_user', null); ev.emit('signedout', {});
          return null;
        }).then(function (m) {
          if (!m) return;
          if (m.activeSos) { if (sosKey(m.activeSos) !== sosKey(B.lastSos)) { B.lastSos = m.activeSos; ev.emit('sos', m.activeSos); } }
          else if (B.lastSos) { var gone = Object.assign({}, B.lastSos, { status: 'resolved' }); B.lastSos = null; ev.emit('sos', gone); }
        });
      }).catch(function () { if (B.online) { B.online = false; ev.emit('conn', { online: false }); } })
        .then(function () { syncing = false; });
    }
    function startPolling() {
      clearInterval(pollTimer);
      pollTimer = setInterval(function () {
        if (document.hidden) return;
        // watchdog: the stream sends a ping every 8 s; if none for 25 s it is stalled, so restart it
        if (STREAM && Date.now() - (B.lastPing || 0) > 25000) { B.transport = 'poll'; if (!B.lastReconnect || Date.now() - B.lastReconnect > 20000) { B.lastReconnect = Date.now(); connectEvents(); } }
        sync();
      }, POLL_MS);
      document.addEventListener('visibilitychange', function () { if (!document.hidden) { connectEvents(); sync(); } });
      window.addEventListener('online', function () { connectEvents(); sync(); });
      window.addEventListener('focus', sync);
    }
    B.sync = sync;

    function http(method, path, body) {
      var opts = { method: method, headers: { 'x-hh-client': B.cid } };
      if (B.token) opts.headers.authorization = 'Bearer ' + B.token;
      if (body !== undefined) { opts.headers['content-type'] = 'application/json'; opts.body = JSON.stringify(body); }
      return fetch(B.base + path, opts).then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) { var e = new Error(j.error || ('HTTP ' + r.status)); e.status = r.status; throw e; }
          return j;
        });
      });
    }

    function connectEvents() {
      if (es) es.close();
      if (!STREAM || typeof EventSource === 'undefined') { B.transport = 'poll'; return; }
      es = new EventSource(B.base + P + '/events?cid=' + B.cid + (B.token ? '&token=' + encodeURIComponent(B.token) : ''));
      es.onopen = function () { sync(); };
      es.onerror = function () { B.transport = 'poll'; /* polling keeps working; the browser retries the stream by itself */ };
      es.addEventListener('ping', function () { B.lastPing = Date.now(); B.transport = 'stream'; });
      es.addEventListener('hello', function () { B.lastPing = Date.now(); B.transport = 'stream'; });
      es.addEventListener('sensor', function (e) {
        var s = JSON.parse(e.data), i = B.state.sensors.findIndex(function (x) { return x.id === s.id; });
        B.lastSync = Date.now(); B.transport = 'stream';
        if (i >= 0) B.state.sensors[i] = s; else B.state.sensors.push(s);
        ev.emit('sensor', s);
      });
      es.addEventListener('alert', function (e) {
        var a = JSON.parse(e.data); B.lastSync = Date.now(); B.transport = 'stream';
        if (seen[a.id]) return; // already delivered by polling
        seen[a.id] = 1; B.state.alerts.unshift(a); ev.emit('alert', a);
      });
      es.addEventListener('center', function (e) {
        var c = JSON.parse(e.data), i = B.state.centers.findIndex(function (x) { return x.id === c.id; });
        if (i >= 0) B.state.centers[i] = c; ev.emit('state');
      });
      es.addEventListener('sos', function (e) {
        var r = JSON.parse(e.data);
        if (sosKey(r) === sosKey(B.lastSos)) return;
        B.lastSos = (r.status === 'resolved' || r.status === 'cancelled') ? null : r; ev.emit('sos', r);
      });
    }

    var serverApi = {
      login: function (u, p) { return http('POST', P + '/auth/login', { username: u, password: p }).then(authed); },
      register: function (d) { return http('POST', P + '/auth/register', d).then(authed); },
      logout: function () { if (B.token) { http('POST', P + '/auth/logout', {}).catch(function () {}); } B.token = null; B.user = null; store('hh_token', null); store('hh_user', null); connectEvents(); },
      sendSos: function (p) { return http('POST', P + '/sos', p).then(function (r) { B.lastSos = r; return r; }); },
      updateSosLocation: function (id, loc) { return http('POST', P + '/sos/' + id + '/location', loc).catch(function () {}); },
      cancelSos: function (id) { return http('POST', P + '/sos/' + id + '/cancel', {}); },
      foundSos: function (id) { return http('POST', P + '/sos/' + id + '/found', {}); },
      activeSos: function () { return http('GET', P + '/me').then(function (m) { return m.activeSos; }); },
      getMessages: function () { return http('GET', P + '/messages'); },
      sendMessage: function (body) { return http('POST', P + '/messages', body); }
    };
    function authed(r) { B.token = r.token; B.user = r.user; store('hh_token', r.token); store('hh_user', r.user); connectEvents(); return r.user; }

    // ============ public ============
    function api() { return B.mode === 'demo' ? demoApi : serverApi; }
    B.login = function (u, p) { return api().login(u, p); };
    B.register = function (d) { return api().register(d); };
    B.logout = function () { return api().logout(); };
    B.sendSos = function (p) { return api().sendSos(p); };
    B.updateSosLocation = function (id, l) { return api().updateSosLocation(id, l); };
    B.cancelSos = function (id) { return api().cancelSos(id); };
    B.foundSos = function (id) { return api().foundSos(id); };
    B.activeSos = function () { return api().activeSos(); };
    B.getMessages = function () { return api().getMessages(); };
    B.sendMessage = function (body) { return api().sendMessage(body); };

    // choose mode: "auto" tries same-origin server, a URL tries that server, "demo" forces demo
    B.start = function (pref) {
      pref = pref || 'auto';
      if (pref === 'demo') { startDemo(); return Promise.resolve(); }
      var base = pref === 'auto' ? '' : pref;
      if (pref === 'auto' && location.protocol === 'file:') { startDemo(); return Promise.resolve(); }
      var ctl = new AbortController(); var t = setTimeout(function () { ctl.abort(); }, 4000);
      return fetch(base + P + '/health', { signal: ctl.signal }).then(function (r) {
        clearTimeout(t); if (!r.ok) throw new Error('no server');
        return r.json();
      }).then(function (j) {
        if (!j || !j.ok) throw new Error('no server');
        return startServer(base);
      }).catch(function () {
        clearTimeout(t);
        B.connectError = pref !== 'auto' ? ('Could not reach ' + pref + '. Staying offline; saved SOS requests will retry when the hub is reachable.') : null;
        startOffline(base);
      });
    };

    return B;
  }

  window.HHBackend = create();
})();
