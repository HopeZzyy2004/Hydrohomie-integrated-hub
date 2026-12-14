/*
 * Map view. Uses Google Maps when the hub has a GOOGLE_MAPS_API_KEY, otherwise Leaflet + OpenStreetMap
 * tiles (needs internet), otherwise a built-in schematic SVG map so the app still works offline.
 *
 * view.update({ me, sensors, centers, sos })
 */
(function () {
  'use strict';
  var Core = window.HHCore;

  function leafletView(host, ctx, onTilesUnavailable) {
    var map = L.map(host, { zoomControl: false, attributionControl: true }).setView([ctx.center.lat, ctx.center.lng], 16);
    var tileLoads = 0, tileErrors = 0;
    var tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
    tiles.on('tileload', function () { tileLoads++; tileErrors = 0; });
    tiles.on('tileerror', function () {
      tileErrors++;
      if (tileErrors >= (tileLoads ? 5 : 2) && onTilesUnavailable) {
        map.remove();
        onTilesUnavailable();
      }
    });
    var g = L.layerGroup().addTo(map);
    var first = true, pickCb = null;
    map.on('click', function (e) { if (pickCb) pickCb({ lat: e.latlng.lat, lng: e.latlng.lng }); });

    function pin(cls, svg, size) {
      size = size || 30;
      return L.divIcon({ className: '', html: '<div class="pin ' + cls + '">' + svg + '</div>', iconSize: [size, size], iconAnchor: [size / 2, size / 2] });
    }
    return {
      kind: 'leaflet',
      update: function (d) {
        g.clearLayers();
        d.sensors.forEach(function (s) {
          var danger = s.status === 'danger', rising = s.status === 'rising';
          L.circle([s.lat, s.lng], { radius: s.zoneRadius || 140, color: danger ? '#DC2626' : '#1D6BF0', weight: 1.5, dashArray: '6 5', fillOpacity: danger ? 0.16 : 0.07, interactive: false }).addTo(g);
          if (danger) {
            L.polyline(s.path, { color: '#DC2626', weight: 10, opacity: 0.92, lineCap: 'round', interactive: false }).addTo(g);
            L.polyline(s.path, { color: '#fff', weight: 2, dashArray: '6 8', opacity: 0.85, interactive: false }).addTo(g);
            var mid = [(s.path[0][0] + s.path[s.path.length - 1][0]) / 2, (s.path[0][1] + s.path[s.path.length - 1][1]) / 2];
            L.marker(mid, { icon: L.divIcon({ className: '', html: '<div class="roadlbl">Road flooded</div>', iconSize: [96, 22], iconAnchor: [48, 36] }), interactive: false }).addTo(g);
          } else if (rising) {
            L.polyline(s.path, { color: '#D97706', weight: 7, opacity: 0.9, dashArray: '10 8', lineCap: 'round', interactive: false }).addTo(g);
          }
          L.marker([s.lat, s.lng], { icon: pin(s.status, ctx.icons.drop), title: s.name })
            .on('click', function () { ctx.onSelect({ type: 'sensor', id: s.id }); }).addTo(g);
        });
        d.centers.forEach(function (c) {
          var cls = 'center' + (!c.open ? ' closed' : (c.occupied >= c.capacity ? ' full' : ''));
          L.marker([c.lat, c.lng], { icon: pin(cls, ctx.icons.home, 32), title: c.name })
            .on('click', function () { ctx.onSelect({ type: 'center', id: c.id }); }).addTo(g);
        });
        if (d.sos) L.marker([d.sos.lat, d.sos.lng], { icon: pin('sos', ctx.icons.alert, 34), interactive: false }).addTo(g);
        if (d.me.accuracy && d.me.accuracy < 300) L.circle([d.me.lat, d.me.lng], { radius: d.me.accuracy, color: '#1D6BF0', weight: 1, fillOpacity: 0.08, interactive: false }).addTo(g);
        L.marker([d.me.lat, d.me.lng], { icon: L.divIcon({ className: '', html: '<div class="me"><b></b><i></i></div>', iconSize: [22, 22], iconAnchor: [11, 11] }), interactive: false, zIndexOffset: 1000 }).addTo(g);
        if (first) { map.setView([d.me.lat, d.me.lng], 16); first = false; }
      },
      focus: function (lat, lng, z) { map.setView([lat, lng], z || 17, { animate: true }); },
      zoom: function (dz) { map.setZoom(map.getZoom() + dz); },
      invalidate: function () { map.invalidateSize(); },
      onPick: function (cb) { pickCb = cb; host.style.cursor = cb ? 'crosshair' : ''; }
    };
  }

  function svgView(host, ctx) {
    host.innerHTML = '<svg class="svgmap" role="img" aria-label="Schematic map of your area"></svg>';
    var svg = host.firstChild;
    var data = null, zoom = 1, pickCb = null, centerOnMe = true, T = null;
    var C = Core.CENTER, kx = 111320 * Math.cos(C.lat * Math.PI / 180), ky = 110540;
    var dark = function () { return document.documentElement.dataset.theme === 'dark'; };

    function P(lat, lng) { return { x: (lng - C.lng) * kx, y: -(lat - C.lat) * ky }; }

    function render() {
      if (!data) return;
      var w = host.clientWidth || 390, h = host.clientHeight || 700;
      var pts = [P(data.me.lat, data.me.lng)];
      data.sensors.forEach(function (s) { s.path.forEach(function (q) { pts.push(P(q[0], q[1])); }); });
      data.centers.forEach(function (c) { pts.push(P(c.lat, c.lng)); });
      if (data.sos) pts.push(P(data.sos.lat, data.sos.lng));
      var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      pts.forEach(function (p) { minX = Math.min(minX, p.x); maxX = Math.max(maxX, p.x); minY = Math.min(minY, p.y); maxY = Math.max(maxY, p.y); });
      var mpp = Math.max((maxX - minX + 180) / (w - 40), (maxY - minY + 180) / Math.max(200, h - 340)) / zoom;
      var me = P(data.me.lat, data.me.lng);
      var cx = centerOnMe ? me.x : (minX + maxX) / 2, cy = centerOnMe ? me.y : (minY + maxY) / 2;
      var oy = h * 0.4;
      T = { cx: cx, cy: cy, mpp: mpp, w: w, oy: oy };
      function S(lat, lng) { var p = P(lat, lng); return { x: w / 2 + (p.x - cx) / mpp, y: oy + (p.y - cy) / mpp }; }

      var bg = dark() ? '#0F1D36' : '#EAF1FB', grid = dark() ? '#17294A' : '#DEE7F3', road = dark() ? '#3A5380' : '#FFFFFF', edge = dark() ? '#1E3050' : '#CBD6E6';
      var out = '<rect width="' + w + '" height="' + h + '" fill="' + bg + '"/>';
      for (var gx = -40; gx < w + 40; gx += 60) out += '<path d="M' + gx + ' 0V' + h + '" stroke="' + grid + '" stroke-width="1"/>';
      for (var gy = -40; gy < h + 40; gy += 60) out += '<path d="M0 ' + gy + 'H' + w + '" stroke="' + grid + '" stroke-width="1"/>';

      data.sensors.forEach(function (s) {
        var a = S(s.path[0][0], s.path[0][1]), b = S(s.path[s.path.length - 1][0], s.path[s.path.length - 1][1]);
        out += '<path d="M' + a.x + ' ' + a.y + 'L' + b.x + ' ' + b.y + '" stroke="' + edge + '" stroke-width="16" stroke-linecap="round"/>';
        out += '<path d="M' + a.x + ' ' + a.y + 'L' + b.x + ' ' + b.y + '" stroke="' + road + '" stroke-width="12" stroke-linecap="round"/>';
      });
      data.sensors.forEach(function (s) {
        var c = S(s.lat, s.lng), r = (s.zoneRadius || 140) / mpp, a = S(s.path[0][0], s.path[0][1]), b = S(s.path[s.path.length - 1][0], s.path[s.path.length - 1][1]);
        var danger = s.status === 'danger';
        out += '<circle cx="' + c.x + '" cy="' + c.y + '" r="' + r + '" fill="' + (danger ? '#DC2626' : '#2F7BFF') + '" fill-opacity="' + (danger ? 0.16 : 0.08) + '" stroke="' + (danger ? '#DC2626' : '#1D6BF0') + '" stroke-dasharray="6 5"/>';
        if (danger) {
          out += '<path d="M' + a.x + ' ' + a.y + 'L' + b.x + ' ' + b.y + '" stroke="#DC2626" stroke-width="11" stroke-linecap="round"/>';
          out += '<path d="M' + a.x + ' ' + a.y + 'L' + b.x + ' ' + b.y + '" stroke="#fff" stroke-width="2" stroke-dasharray="6 8" opacity=".85"/>';
          var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
          out += '<rect x="' + (mx - 48) + '" y="' + (my - 34) + '" width="96" height="22" rx="11" fill="#DC2626"/><text x="' + mx + '" y="' + (my - 19) + '" text-anchor="middle" font-size="11" font-weight="700" fill="#fff">Road flooded</text>';
        } else if (s.status === 'rising') {
          out += '<path d="M' + a.x + ' ' + a.y + 'L' + b.x + ' ' + b.y + '" stroke="#D97706" stroke-width="8" stroke-dasharray="10 8" stroke-linecap="round"/>';
        }
        out += '<text x="' + (c.x + 20) + '" y="' + (c.y + 4) + '" font-size="11" font-weight="600" fill="' + (dark() ? '#D5E0F5' : '#334155') + '" stroke="' + bg + '" stroke-width="3.5" paint-order="stroke" stroke-linejoin="round">' + ctx.esc(s.name) + '</text>';
      });
      function marker(x, y, color, svgIcon, sel, round) {
        var r = 15;
        return '<g ' + (sel ? 'data-sel="' + sel + '" style="cursor:pointer"' : '') + ' transform="translate(' + x + ' ' + y + ')">' +
          (round ? '<circle r="' + r + '" fill="' + color + '" stroke="#fff" stroke-width="3"/>' : '<rect x="-15" y="-15" width="30" height="30" rx="9" fill="' + color + '" stroke="#fff" stroke-width="3"/>') +
          '<g transform="translate(-8 -8) scale(.667)" color="#fff" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' + svgIcon.replace(/^<svg[^>]*>|<\/svg>$/g, '') + '</g></g>';
      }
      data.centers.forEach(function (c) {
        var p = S(c.lat, c.lng);
        out += marker(p.x, p.y, (!c.open || c.occupied >= c.capacity) ? '#64748B' : '#15803D', ctx.icons.home, 'center:' + c.id, false);
      });
      data.sensors.forEach(function (s) {
        var p = S(s.lat, s.lng);
        out += marker(p.x, p.y, s.status === 'danger' ? '#DC2626' : (s.status === 'rising' ? '#D97706' : '#15803D'), ctx.icons.drop, 'sensor:' + s.id, true);
      });
      if (data.sos) { var q = S(data.sos.lat, data.sos.lng); out += marker(q.x, q.y, '#DC2626', ctx.icons.alert, '', true); }
      var m = S(data.me.lat, data.me.lng);
      out += '<circle cx="' + m.x + '" cy="' + m.y + '" r="22" fill="#1D6BF0" fill-opacity=".22"><animate attributeName="r" values="12;30;12" dur="2.4s" repeatCount="indefinite"/></circle>';
      out += '<circle cx="' + m.x + '" cy="' + m.y + '" r="9" fill="#1D6BF0" stroke="#fff" stroke-width="3.5"/>';
      out += '<text x="' + m.x + '" y="' + (m.y - 18) + '" text-anchor="middle" font-size="11" font-weight="700" fill="' + (dark() ? '#9CC2FF' : '#1456C4') + '">You</text>';
      svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
      svg.innerHTML = out;
    }

    svg.addEventListener('click', function (e) {
      var g = e.target.closest && e.target.closest('[data-sel]');
      if (g) { var parts = g.getAttribute('data-sel').split(':'); ctx.onSelect({ type: parts[0], id: parts[1] }); return; }
      if (pickCb && T) {
        var r = svg.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
        var px = (x - T.w / 2) * T.mpp + T.cx, py = (y - T.oy) * T.mpp + T.cy;
        pickCb({ lat: C.lat - py / ky, lng: C.lng + px / kx });
      }
    });
    window.addEventListener('resize', render);

    return {
      kind: 'svg',
      update: function (d) { data = d; render(); },
      focus: function () { centerOnMe = true; zoom = 1; render(); },
      zoom: function (dz) { zoom = Math.max(0.5, Math.min(6, zoom * (dz > 0 ? 1.4 : 1 / 1.4))); render(); },
      invalidate: function () { render(); },
      onPick: function (cb) { pickCb = cb; }
    };
  }


  /* ---------- Google Maps (used when GOOGLE_MAPS_API_KEY is set on the hub) ---------- */
  var GKEY = (window.HH_MAPS && window.HH_MAPS.google) || '';
  var gLoader = null;
  function loadGoogle() {
    if (gLoader) return gLoader;
    gLoader = new Promise(function (resolve, reject) {
      if (window.google && google.maps && google.maps.Map) { resolve(); return; }
      var timer = setTimeout(function () { reject(new Error('timeout')); }, 10000);
      window.__hhGmapsReady = function () { clearTimeout(timer); resolve(); };
      var sc = document.createElement('script');
      sc.src = 'https://maps.googleapis.com/maps/api/js?key=' + encodeURIComponent(GKEY) + '&v=weekly&callback=__hhGmapsReady';
      sc.async = true;
      sc.onerror = function () { clearTimeout(timer); reject(new Error('blocked')); };
      document.head.appendChild(sc);
    });
    return gLoader;
  }

  function googleView(host, ctx) {
    var gm = google.maps;
    var map = new gm.Map(host, { center: { lat: ctx.center.lat, lng: ctx.center.lng }, zoom: 16, disableDefaultUI: true,
      clickableIcons: false, gestureHandling: 'greedy', maxZoom: 20 });
    var items = [], first = true, pickCb = null;

    function Pin(lat, lng, html, w, h, ax, ay, onClick, title, z) {
      gm.OverlayView.call(this);
      this.pos = new gm.LatLng(lat, lng); this.html = html; this.w = w; this.h = h; this.ax = ax; this.ay = ay;
      this.onClick = onClick; this.title = title; this.z = z || 0; this.div = null;
      this.setMap(map);
    }
    Pin.prototype = Object.create(gm.OverlayView.prototype);
    Pin.prototype.constructor = Pin;
    Pin.prototype.onAdd = function () {
      var d = document.createElement('div'), self = this;
      d.style.position = 'absolute'; d.style.width = this.w + 'px'; d.style.height = this.h + 'px'; d.style.zIndex = this.z;
      d.innerHTML = this.html;
      if (this.title) { d.title = this.title; }
      if (this.onClick) {
        d.style.cursor = 'pointer';
        d.addEventListener('click', function (e) { e.stopPropagation(); self.onClick(); });
      } else { d.style.pointerEvents = 'none'; }
      this.div = d;
      this.getPanes().overlayMouseTarget.appendChild(d);
    };
    Pin.prototype.draw = function () {
      var p = this.getProjection(); if (!p || !this.div) { return; }
      var px = p.fromLatLngToDivPixel(this.pos);
      this.div.style.left = (px.x - this.ax) + 'px'; this.div.style.top = (px.y - this.ay) + 'px';
    };
    Pin.prototype.onRemove = function () { if (this.div && this.div.parentNode) { this.div.parentNode.removeChild(this.div); } this.div = null; };

    function add(x) { items.push(x); return x; }
    function pin(lat, lng, cls, svg, size, onClick, title) {
      size = size || 30;
      return add(new Pin(lat, lng, '<div class="pin ' + cls + '">' + svg + '</div>', size, size, size / 2, size / 2, onClick, title));
    }
    function circle(lat, lng, r, color, weight, fillOpacity) {
      return add(new gm.Circle({ map: map, center: { lat: lat, lng: lng }, radius: r, strokeColor: color, strokeOpacity: 0.85,
        strokeWeight: weight, fillColor: color, fillOpacity: fillOpacity, clickable: false }));
    }
    function line(path, color, weight, opacity, dash, z) {
      var pts = path.map(function (q) { return { lat: q[0], lng: q[1] }; });
      return add(new gm.Polyline({ map: map, path: pts, clickable: false, zIndex: z || 1, strokeColor: color,
        strokeOpacity: dash ? 0 : opacity, strokeWeight: weight,
        icons: dash ? [{ icon: { path: 'M 0,-1 0,1', strokeOpacity: opacity, strokeColor: color, strokeWeight: weight, scale: dash }, offset: '0', repeat: (dash * 4) + 'px' }] : undefined }));
    }

    map.addListener('click', function (e) { if (pickCb) { pickCb({ lat: e.latLng.lat(), lng: e.latLng.lng() }); } });

    return {
      kind: 'google',
      update: function (d) {
        items.forEach(function (x) { x.setMap(null); });
        items = [];
        d.sensors.forEach(function (s) {
          var danger = s.status === 'danger', rising = s.status === 'rising';
          circle(s.lat, s.lng, s.zoneRadius || 140, danger ? '#DC2626' : '#1D6BF0', 1.5, danger ? 0.16 : 0.07);
          if (danger) {
            line(s.path, '#DC2626', 10, 0.92, 0, 2);
            line(s.path, '#FFFFFF', 2, 0.85, 2, 3);
            var mid = [(s.path[0][0] + s.path[s.path.length - 1][0]) / 2, (s.path[0][1] + s.path[s.path.length - 1][1]) / 2];
            add(new Pin(mid[0], mid[1], '<div class="roadlbl">Road flooded</div>', 96, 22, 48, 36, null, '', 5));
          } else if (rising) {
            line(s.path, '#D97706', 7, 0.9, 3, 2);
          }
          pin(s.lat, s.lng, s.status, ctx.icons.drop, 30, function () { ctx.onSelect({ type: 'sensor', id: s.id }); }, s.name);
        });
        d.centers.forEach(function (c) {
          var cls = 'center' + (!c.open ? ' closed' : (c.occupied >= c.capacity ? ' full' : ''));
          pin(c.lat, c.lng, cls, ctx.icons.home, 32, function () { ctx.onSelect({ type: 'center', id: c.id }); }, c.name);
        });
        if (d.sos) { pin(d.sos.lat, d.sos.lng, 'sos', ctx.icons.alert, 34, null); }
        if (d.me.accuracy && d.me.accuracy < 300) { circle(d.me.lat, d.me.lng, d.me.accuracy, '#1D6BF0', 1, 0.08); }
        add(new Pin(d.me.lat, d.me.lng, '<div class="me"><b></b><i></i></div>', 22, 22, 11, 11, null, '', 1000));
        if (first) { map.setCenter({ lat: d.me.lat, lng: d.me.lng }); map.setZoom(16); first = false; }
      },
      focus: function (lat, lng, z) { map.panTo({ lat: lat, lng: lng }); map.setZoom(z || 17); },
      zoom: function (dz) { map.setZoom((map.getZoom() || 16) + dz); },
      invalidate: function () { gm.event.trigger(map, 'resize'); },
      onPick: function (cb) { pickCb = cb; map.setOptions({ draggableCursor: cb ? 'crosshair' : null }); }
    };
  }

  /* Starts as a placeholder, becomes Google Maps when it has loaded, or falls back to the
     OpenStreetMap / schematic map if the key is wrong, blocked or offline. */
  function lazyGoogle(host, ctx) {
    var real = null, lastUpdate = null, lastFocus = null, zoomDelta = 0, pickCb = null, failed = false;
    var proxy = {
      kind: 'google',
      update: function (d) { lastUpdate = d; if (real) { real.update(d); } },
      focus: function (a, b, c) { lastFocus = [a, b, c]; if (real) { real.focus(a, b, c); } },
      zoom: function (dz) { if (real) { real.zoom(dz); } else { zoomDelta += dz; } },
      invalidate: function () { if (real) { real.invalidate(); } },
      onPick: function (cb) { pickCb = cb; if (real) { real.onPick(cb); } }
    };
    function adopt(view) {
      real = view; proxy.kind = view.kind;
      if (pickCb) { view.onPick(pickCb); }
      if (lastUpdate) { view.update(lastUpdate); }
      if (lastFocus) { view.focus(lastFocus[0], lastFocus[1], lastFocus[2]); }
      if (zoomDelta) { view.zoom(zoomDelta); }
    }
    function fallBack(why) {
      if (failed) { return; }
      failed = true; console.warn('Google Maps unavailable (' + why + '); using the OpenStreetMap map');
      host.innerHTML = '';
      adopt(plainView(host, ctx));
      var note = document.getElementById('mnote'); if (note) { note.classList.toggle('hidden', proxy.kind !== 'svg'); }
    }
    window.gm_authFailure = function () { fallBack('key rejected'); };
    loadGoogle().then(function () {
      if (failed) { return; }
      try { adopt(googleView(host, ctx)); } catch (e) { fallBack(e.message); }
    }, function (e) { fallBack(e.message); });
    return proxy;
  }

  function plainView(host, ctx) {
    if (window.L && typeof L.map === 'function' && navigator.onLine !== false) {
      var real = null, latest = null, pick = null;
      var proxy = {
        kind: 'leaflet',
        update: function (data) { latest = data; if (real) real.update(data); },
        focus: function (lat, lng, zoom) { if (real) real.focus(lat, lng, zoom); },
        zoom: function (delta) { if (real) real.zoom(delta); },
        invalidate: function () { if (real) real.invalidate(); },
        onPick: function (callback) { pick = callback; if (real) real.onPick(callback); }
      };
      function useSchematic() {
        if (proxy.kind === 'svg') return;
        host.innerHTML = '';
        real = svgView(host, ctx);
        proxy.kind = real.kind;
        if (latest) real.update(latest);
        if (pick) real.onPick(pick);
        var note = document.getElementById('mnote');
        if (note) note.classList.remove('hidden');
      }
      try {
        real = leafletView(host, ctx, useSchematic);
        return proxy;
      } catch (e) {
        console.warn('Leaflet failed, using schematic map', e);
        host.innerHTML = '';
      }
    }
    return svgView(host, ctx);
  }

  window.HHMap = {
    create: function (host, ctx) { return GKEY ? lazyGoogle(host, ctx) : plainView(host, ctx); }
  };
})();
