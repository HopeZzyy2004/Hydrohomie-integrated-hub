(function () {
  'use strict';
  var box = document.getElementById('live-map');
  if (!box) { return; }
  var statusEl = document.getElementById('live-map-status');
  var zoneRows = document.getElementById('live-map-rows');
  var centerRows = document.getElementById('live-map-centers');
  var STATE_URL = box.getAttribute('data-state-url') || '/api/app/state';
  var COLORS = { normal: '#1f7a4d', rising: '#b45f06', danger: '#b91c1c', offline: '#5f6b7a' };
  var LABELS = { normal: 'Normal', rising: 'Water rising', danger: 'Danger', offline: 'No recent reading' };
  var map = null, layer = null, fitted = false;

  function el(tag, text) {
    var node = document.createElement(tag);
    if (text !== undefined && text !== null) { node.textContent = text; }
    return node;
  }
  function clear(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }
  function isNum(v) { return typeof v === 'number' && isFinite(v); }
  function stateOf(s) {
    var st = COLORS[s.status] ? s.status : 'normal';
    return (s.online === false && st === 'normal') ? 'offline' : st;
  }
  function labelOf(s) {
    var st = stateOf(s), text = LABELS[st];
    return (s.online === false && st !== 'offline') ? text + ' (last reading)' : text;
  }
  function levelOf(s) {
    if (!isNum(s.level)) { return 'Not available'; }
    var text = s.level.toFixed(2) + ' m';
    if (s.trend === 'rising') { text += ', rising'; }
    if (s.trend === 'falling') { text += ', falling'; }
    return text;
  }
  function ago(iso) {
    var t = new Date(iso).getTime();
    if (!isFinite(t)) { return ''; }
    var minutes = Math.max(0, Math.round((Date.now() - t) / 60000));
    if (minutes < 1) { return 'just now'; }
    if (minutes < 60) { return minutes + ' min ago'; }
    var hours = Math.round(minutes / 60);
    return hours < 48 ? hours + ' h ago' : Math.round(hours / 24) + ' days ago';
  }
  function row(cells) {
    var tr = document.createElement('tr');
    cells.forEach(function (c) { tr.appendChild(el('td', c)); });
    return tr;
  }

  function renderTables(data) {
    clear(zoneRows);
    if (!data.sensors.length) {
      zoneRows.appendChild(row(['No zones with a position yet.', '', '', '']));
    }
    data.sensors.forEach(function (s) {
      zoneRows.appendChild(row([String(s.name), labelOf(s), levelOf(s), ago(s.updatedAt)]));
    });
    if (!centerRows) { return; }
    clear(centerRows);
    if (!data.centers.length) {
      centerRows.appendChild(row(['No evacuation centers listed yet.', '', '', '']));
    }
    data.centers.forEach(function (c) {
      var places = isNum(c.capacity) ? c.occupied + ' of ' + c.capacity : '';
      centerRows.appendChild(row([String(c.name), c.open ? 'Open' : 'Closed', places, c.phone || '']));
    });
  }

  function popup(lines) {
    var wrap = document.createElement('div');
    lines.forEach(function (line, i) {
      var p = el(i === 0 ? 'strong' : 'div', line);
      wrap.appendChild(p);
    });
    return wrap;
  }

  function renderMap(data) {
    var sensors = data.sensors.filter(function (s) { return isNum(s.lat) && isNum(s.lng); });
    var centers = data.centers.filter(function (c) { return isNum(c.lat) && isNum(c.lng); });
    if (!sensors.length && !centers.length) {
      box.hidden = true;
      return 'Positions of the sensors have not been added yet.';
    }
    if (typeof L === 'undefined') {
      box.hidden = true;
      return 'The map could not load. The tables below show the same information.';
    }
    box.hidden = false;
    if (!map) {
      map = L.map(box, { scrollWheelZoom: false });
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'
      }).addTo(map);
      layer = L.layerGroup().addTo(map);
    }
    layer.clearLayers();
    var points = [];
    sensors.forEach(function (s) {
      var st = stateOf(s), color = COLORS[st];
      if (st === 'danger' && Array.isArray(s.path) && s.path.length > 1) {
        L.polyline(s.path, { color: color, weight: 6, opacity: 0.8 }).addTo(layer);
      }
      var marker = L.circleMarker([s.lat, s.lng], {
        radius: 11, color: '#ffffff', weight: 3, fillColor: color, fillOpacity: 0.95
      }).addTo(layer);
      marker.bindPopup(popup([String(s.name), labelOf(s), 'Water level: ' + levelOf(s), 'Updated ' + ago(s.updatedAt)]));
      points.push([s.lat, s.lng]);
    });
    centers.forEach(function (c) {
      var icon = L.divIcon({ className: 'live-center-icon', iconSize: [18, 18] });
      var marker = L.marker([c.lat, c.lng], { icon: icon, title: String(c.name) }).addTo(layer);
      var places = isNum(c.capacity) ? c.occupied + ' of ' + c.capacity + ' places taken' : '';
      marker.bindPopup(popup(['Evacuation center: ' + c.name, c.open ? 'Open' : 'Closed', places, c.address || '', c.phone || '']));
      points.push([c.lat, c.lng]);
    });
    map.invalidateSize();
    if (!fitted) {
      if (points.length === 1) { map.setView(points[0], 16); }
      else { map.fitBounds(L.latLngBounds(points).pad(0.2), { maxZoom: 17 }); }
      fitted = true;
    }
    return '';
  }

  function refresh() {
    fetch(STATE_URL, { headers: { Accept: 'application/json' }, cache: 'no-store', credentials: 'omit' })
      .then(function (r) {
        if (!r.ok) { throw new Error('HTTP ' + r.status); }
        return r.json();
      })
      .then(function (data) {
        data.sensors = Array.isArray(data.sensors) ? data.sensors : [];
        data.centers = Array.isArray(data.centers) ? data.centers : [];
        renderTables(data);
        var problem = renderMap(data);
        var quiet = data.sensors.length > 0 && data.sensors.every(function (s) { return s.online === false; });
        if (problem) { statusEl.textContent = problem; }
        else if (quiet) { statusEl.textContent = 'The sensors have not reported recently. The readings shown may be out of date.'; }
        else { statusEl.textContent = 'Updated ' + new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) + '. This page refreshes by itself.'; }
      })
      .catch(function () {
        statusEl.textContent = 'Live data is unavailable right now. Showing the last readings received.';
      });
  }

  refresh();
  setInterval(function () { if (!document.hidden) { refresh(); } }, 15000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) { refresh(); } });
})();
