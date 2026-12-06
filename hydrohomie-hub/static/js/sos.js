(function () {
  "use strict";

  var POLL_MS = 3000;
  var list = document.getElementById("sos-list");
  var updated = document.getElementById("updated");
  var connError = document.getElementById("connection-error");
  var emptyMsg = document.getElementById("empty");
  var soundBtn = document.getElementById("sound-toggle");
  var url = list.dataset.url, statusUrl = list.dataset.statusUrl, csrf = list.dataset.csrf;
  var known = null;        // ids already seen, so only NEW requests ring
  var soundOn = false, ctx = null, ringTimer = null, lastData = [];
  var baseTitle = document.title;

  var LABEL = { sent: "NEW", received: "Received", dispatched: "Rescuers on the way", arrived: "Rescuers arrived",
                resolved: "Resolved", cancelled: "Cancelled by resident" };
  var BADGE = { sent: "text-bg-danger", received: "text-bg-warning", dispatched: "text-bg-primary",
                arrived: "text-bg-info", resolved: "text-bg-success", cancelled: "text-bg-secondary" };
  var ACTIONS = { sent: [["received", "Acknowledge", "btn-warning"], ["dispatched", "Dispatch rescuers", "btn-primary"], ["resolved", "Resolve", "btn-success"]],
                  received: [["dispatched", "Dispatch rescuers", "btn-primary"], ["resolved", "Resolve", "btn-success"]],
                  dispatched: [["arrived", "Rescuers arrived", "btn-info"], ["resolved", "Resolve", "btn-success"]],
                  arrived: [["resolved", "Resolve", "btn-success"]] };

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text !== undefined) { n.textContent = text; }
    return n;
  }

  function ago(iso) {
    var s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
    if (s < 60) { return s + " s ago"; }
    if (s < 3600) { return Math.round(s / 60) + " min ago"; }
    return Math.round(s / 3600) + " h ago";
  }

  // ----- alarm for new requests (browsers need one click before sound is allowed) -----
  function beepOnce() {
    if (!soundOn || !ctx) { return; }
    [0, 0.35, 0.7].forEach(function (t) {
      var o = ctx.createOscillator(), g = ctx.createGain();
      o.type = "square"; o.frequency.value = 880;
      g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
      g.gain.exponentialRampToValueAtTime(0.4, ctx.currentTime + t + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.28);
      o.connect(g); g.connect(ctx.destination);
      o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + 0.3);
    });
  }
  function updateRinging(items) {
    var fresh = items.some(function (r) { return r.status === "sent"; });
    if (fresh && !ringTimer) { beepOnce(); ringTimer = setInterval(beepOnce, 4000); }
    if (!fresh && ringTimer) { clearInterval(ringTimer); ringTimer = null; }
    var count = items.filter(function (r) { return r.status === "sent"; }).length;
    document.title = (count ? "(" + count + " NEW SOS) " : "") + baseTitle;
  }
  soundBtn.addEventListener("click", function () {
    soundOn = !soundOn;
    if (soundOn) {
      try { ctx = ctx || new (window.AudioContext || window.webkitAudioContext)(); ctx.resume(); } catch (e) { soundOn = false; }
    }
    soundBtn.textContent = soundOn ? "Sound on" : "Sound off";
    soundBtn.classList.toggle("btn-success", soundOn);
    if (soundOn) { updateRinging(lastData); }
  });

  function setStatus(id, status) {
    var body = new URLSearchParams({ status: status });
    return fetch(statusUrl.replace("/0/", "/" + id + "/"), {
      method: "POST", credentials: "same-origin", body: body,
      headers: { "X-CSRFToken": csrf, "Content-Type": "application/x-www-form-urlencoded" }
    }).then(function (r) { return r.json().then(function (j) { if (!r.ok) { throw new Error(j.error || "failed"); } }); })
      .then(poll).catch(function (e) { alert(e.message); poll(); });
  }

  function row(label, value) {
    var d = el("div", "d-flex justify-content-between gap-3");
    d.appendChild(el("span", "text-body-secondary", label));
    d.appendChild(el("span", "fw-semibold text-end", value || "-"));
    return d;
  }

  function card(r) {
    var done = r.status === "resolved" || r.status === "cancelled";
    var c = el("div", "card shadow-sm mb-3" + (r.status === "sent" ? " border-danger border-2" : "") + (done ? " opacity-50" : ""));
    var b = el("div", "card-body");
    var top = el("div", "d-flex justify-content-between align-items-start gap-2 mb-1");
    var h = el("div");
    h.appendChild(el("h2", "h5 mb-0", r.name));
    h.appendChild(el("small", "text-body-secondary", r.kind + " · sent " + ago(r.createdAt)));
    top.appendChild(h);
    top.appendChild(el("span", "badge " + (BADGE[r.status] || "text-bg-secondary"), LABEL[r.status] || r.status));
    b.appendChild(top);

    var lat = Number(r.lat), lng = Number(r.lng);
    var coords = lat.toFixed(6) + ", " + lng.toFixed(6);
    var loc = el("div", "my-2");
    loc.appendChild(el("div", "fs-5 fw-bold", coords));
    loc.appendChild(el("small", "text-body-secondary",
      (r.locationSource === "gps" ? "GPS" : "Pinned on map") + (r.accuracy != null ? " ±" + Math.round(r.accuracy) + " m" : "") +
      " · location updated " + ago(r.updatedAt)));
    b.appendChild(loc);

    var links = el("div", "mb-2 d-flex gap-2 flex-wrap");
    [["Open in Google Maps", "https://www.google.com/maps?q=" + lat + "," + lng],
     ["Open in OpenStreetMap", "https://www.openstreetmap.org/?mlat=" + lat + "&mlon=" + lng + "#map=18/" + lat + "/" + lng]]
      .forEach(function (l) {
        var a = el("a", "btn btn-outline-secondary btn-sm", l[0]);
        a.href = l[1]; a.target = "_blank"; a.rel = "noopener noreferrer";
        links.appendChild(a);
      });
    b.appendChild(links);

    b.appendChild(row("Phone", r.phone));
    if (r.phone) { var call = el("a", "small", "Call " + r.phone); call.href = "tel:" + r.phone.replace(/[^+\d]/g, ""); b.lastChild.lastChild.textContent = ""; b.lastChild.lastChild.appendChild(call); }
    b.appendChild(row("Emergency contact", r.emergencyContact));
    b.appendChild(row("Home address", r.address));
    if (r.note) { b.appendChild(row("Note", r.note)); }

    var acts = ACTIONS[r.status] || [];
    if (acts.length) {
      var bar = el("div", "d-flex gap-2 flex-wrap mt-3");
      acts.forEach(function (a) {
        var btn = el("button", "btn btn-sm " + a[2], a[1]);
        btn.type = "button";
        btn.addEventListener("click", function () { btn.disabled = true; setStatus(r.id, a[0]); });
        bar.appendChild(btn);
      });
      b.appendChild(bar);
    }
    c.appendChild(b);
    return c;
  }

  function render(items) {
    lastData = items;
    list.textContent = "";
    items.forEach(function (r) { list.appendChild(card(r)); });
    emptyMsg.classList.toggle("d-none", items.length > 0);
  }

  function poll() {
    return fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) {
        var type = r.headers.get("content-type") || "";
        if (!r.ok || r.redirected || type.indexOf("json") < 0) { throw new Error("offline"); }
        return r.json();
      })
      .then(function (data) {
        connError.classList.add("d-none");
        var items = data.requests;
        var ids = items.map(function (r) { return r.id; });
        if (known !== null) {
          items.forEach(function (r) { if (known.indexOf(r.id) < 0 && r.status === "sent") { beepOnce(); } });
        }
        known = ids;
        render(items);
        updateRinging(items);
        updated.textContent = "Updated " + new Date().toLocaleTimeString();
      })
      .catch(function () { connError.classList.remove("d-none"); });
  }

  poll();
  setInterval(poll, POLL_MS);
})();
