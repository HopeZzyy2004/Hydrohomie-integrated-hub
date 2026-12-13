/*
 * HydroHomie core: shared by the Node server and the in-browser demo mode,
 * so both behave identically. No dependencies.
 *
 * Sensor / center / road coordinates below are PLACEHOLDERS around NHA,
 * Kauswagan, Cagayan de Oro. Replace them with your surveyed sensor
 * positions (or load your own seed via createCore(seed)).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.HHCore = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var CENTER = { lat: 8.4968, lng: 124.6394 }; // Kauswagan, Cagayan de Oro (philatlas.com)
  var THRESH = { rising: 0.5, danger: 1.0 };   // metres

  function statusFor(level) {
    if (level >= THRESH.danger) return 'danger';
    if (level >= THRESH.rising) return 'rising';
    return 'normal';
  }

  function toRad(d) { return d * Math.PI / 180; }

  function haversine(a, b) {
    var R = 6371000;
    var dLat = toRad(b.lat - a.lat), dLng = toRad(b.lng - a.lng);
    var s = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
      Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * Math.sin(dLng / 2) * Math.sin(dLng / 2);
    return 2 * R * Math.atan2(Math.sqrt(s), Math.sqrt(1 - s));
  }

  // distance in metres from point p to segment a-b (local flat projection)
  function distToSegment(p, a, b) {
    var kx = 111320 * Math.cos(toRad(p.lat)), ky = 110540;
    var px = (p.lng - a.lng) * kx, py = (p.lat - a.lat) * ky;
    var bx = (b.lng - a.lng) * kx, by = (b.lat - a.lat) * ky;
    var len2 = bx * bx + by * by;
    var t = len2 === 0 ? 0 : Math.max(0, Math.min(1, (px * bx + py * by) / len2));
    var dx = px - t * bx, dy = py - t * by;
    return Math.sqrt(dx * dx + dy * dy);
  }

  function distToPath(p, path) {
    var best = Infinity;
    for (var i = 0; i < path.length - 1; i++) {
      var d = distToSegment(p, { lat: path[i][0], lng: path[i][1] }, { lat: path[i + 1][0], lng: path[i + 1][1] });
      if (d < best) best = d;
    }
    return best;
  }

  // Straight-line route check: does the line me -> target pass within `buffer` m of a flooded road?
  function routeCrossesFlood(from, to, sensors, buffer) {
    buffer = buffer || 40;
    for (var s = 0; s < sensors.length; s++) {
      var sn = sensors[s];
      if (sn.status !== 'danger') continue;
      for (var i = 0; i <= 24; i++) {
        var t = i / 24;
        var pt = { lat: from.lat + (to.lat - from.lat) * t, lng: from.lng + (to.lng - from.lng) * t };
        if (distToPath(pt, sn.path) < buffer) return sn;
      }
    }
    return null;
  }

  function defaultSeed() {
    return {
      sensors: [
        { id: 'HH-01', name: 'School Rd', lat: 8.4985, lng: 124.6380, path: [[8.4985, 124.6362], [8.4985, 124.6398]], level: 0.2 },
        { id: 'HH-02', name: 'Market St', lat: 8.4968, lng: 124.6412, path: [[8.4968, 124.6396], [8.4968, 124.6428]], level: 0.3 },
        { id: 'HH-03', name: 'Riverside Rd', lat: 8.4950, lng: 124.6394, path: [[8.4950, 124.6374], [8.4950, 124.6414]], level: 0.3 }
      ],
      centers: [
        { id: 'EC-A', name: 'Evacuation Center A', lat: 8.4990, lng: 124.6420, capacity: 200, occupied: 86, open: true },
        { id: 'EC-B', name: 'Evacuation Center B', lat: 8.5006, lng: 124.6368, capacity: 200, occupied: 148, open: true },
        { id: 'EC-C', name: 'Evacuation Center C', lat: 8.4934, lng: 124.6432, capacity: 150, occupied: 40, open: true },
        { id: 'EC-D', name: 'Evacuation Center D', lat: 8.5022, lng: 124.6402, capacity: 120, occupied: 120, open: true }
      ]
    };
  }

  var SOS_STATUSES = ['sent', 'received', 'dispatched', 'arrived', 'resolved', 'cancelled'];
  var uid = 0;
  function newId(p) { uid++; return p + '_' + Date.now().toString(36) + uid.toString(36) + Math.random().toString(36).slice(2, 5); }

  function createCore(seed) {
    seed = seed || defaultSeed();
    var listeners = {};
    var state = { sensors: [], centers: [], alerts: [], sos: [] };

    seed.sensors.forEach(function (s) {
      state.sensors.push({
        id: s.id, name: s.name, lat: s.lat, lng: s.lng, path: s.path, zoneRadius: s.zoneRadius || 140,
        level: s.level, prev: s.level, status: statusFor(s.level), trend: 'steady',
        battery: s.battery == null ? 100 : s.battery, updatedAt: new Date().toISOString()
      });
    });
    seed.centers.forEach(function (c) { state.centers.push(Object.assign({}, c)); });

    function on(type, fn) {
      (listeners[type] = listeners[type] || []).push(fn);
      return function () { listeners[type] = listeners[type].filter(function (f) { return f !== fn; }); };
    }
    function emit(type, payload) {
      (listeners[type] || []).concat(listeners['*'] || []).forEach(function (fn) {
        try { fn(payload, type); } catch (e) { /* listener errors must not break the core */ }
      });
    }

    function addAlert(a) {
      var alert = Object.assign({ id: newId('al'), ts: new Date().toISOString(), level: 'info', sensorId: null }, a);
      state.alerts.unshift(alert);
      if (state.alerts.length > 100) state.alerts.length = 100;
      emit('alert', alert);
      return alert;
    }

    function setLevel(sensorId, level, meta) {
      var s = state.sensors.find(function (x) { return x.id === sensorId; });
      if (!s) return null;
      level = Math.max(0, Math.min(3, Number(level)));
      if (!isFinite(level)) return null;
      var oldStatus = s.status;
      s.prev = s.level;
      s.level = Math.round(level * 100) / 100;
      s.status = statusFor(s.level);
      s.trend = s.level > s.prev + 0.02 ? 'rising' : (s.level < s.prev - 0.02 ? 'falling' : 'steady');
      s.updatedAt = new Date().toISOString();
      if (meta && meta.battery != null) s.battery = meta.battery;
      emit('sensor', s);
      if (s.status !== oldStatus) {
        var lv = s.level.toFixed(1) + ' m';
        if (s.status === 'danger') {
          addAlert({ level: 'danger', sensorId: s.id, title: 'Flood alert · ' + s.name,
            body: 'Water level reached ' + lv + '. Road is flooded and impassable. Avoid the area.' });
        } else if (s.status === 'rising') {
          if (oldStatus === 'normal') {
            addAlert({ level: 'warning', sensorId: s.id, title: 'Water level rising · ' + s.name,
              body: 'Sensor ' + s.id + ' reads ' + lv + ' and is still rising. Stay alert and prepare to move.' });
          } else {
            addAlert({ level: 'warning', sensorId: s.id, title: 'Water level easing · ' + s.name,
              body: 'Sensor ' + s.id + ' dropped to ' + lv + '. The road may still be unsafe. Stay alert.' });
          }
        } else {
          addAlert({ level: 'clear', sensorId: s.id, title: 'All clear · ' + s.name,
            body: 'Water level is back to normal (' + lv + '). The road is passable.' });
        }
      }
      return s;
    }

    function createSos(data) {
      var rec = {
        id: newId('sos'), userId: data.userId || null, name: data.name || 'Unknown resident',
        phone: data.phone || '', emergencyContact: data.emergencyContact || '', address: data.address || '',
        kind: data.kind || 'Need evacuation', note: data.note || '',
        lat: Number(data.lat), lng: Number(data.lng), accuracy: data.accuracy == null ? null : Number(data.accuracy),
        locationSource: data.locationSource || 'gps',
        status: 'sent', createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(),
        history: [{ status: 'sent', ts: new Date().toISOString() }]
      };
      state.sos.unshift(rec);
      emit('sos', rec);
      return rec;
    }

    function setSosStatus(id, status, by) {
      var r = state.sos.find(function (x) { return x.id === id; });
      if (!r || SOS_STATUSES.indexOf(status) < 0) return null;
      if (r.status === status) return r;
      r.status = status;
      r.updatedAt = new Date().toISOString();
      r.history.push({ status: status, ts: r.updatedAt, by: by || 'system' });
      emit('sos', r);
      return r;
    }

    function updateSosLocation(id, loc) {
      var r = state.sos.find(function (x) { return x.id === id; });
      if (!r || ['resolved', 'cancelled'].indexOf(r.status) >= 0) return null;
      r.lat = Number(loc.lat); r.lng = Number(loc.lng);
      r.accuracy = loc.accuracy == null ? r.accuracy : Number(loc.accuracy);
      r.updatedAt = new Date().toISOString();
      emit('sos', r);
      return r;
    }

    return {
      state: state, on: on, emit: emit, addAlert: addAlert, setLevel: setLevel,
      createSos: createSos, setSosStatus: setSosStatus, updateSosLocation: updateSosLocation,
      snapshot: function () { return JSON.parse(JSON.stringify({ sensors: state.sensors, centers: state.centers, alerts: state.alerts })); }
    };
  }

  return {
    CENTER: CENTER, THRESH: THRESH, SOS_STATUSES: SOS_STATUSES,
    statusFor: statusFor, haversine: haversine, distToPath: distToPath, routeCrossesFlood: routeCrossesFlood,
    defaultSeed: defaultSeed, createCore: createCore
  };
});
