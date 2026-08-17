/* Shared plumbing: the array schema, data loading, formatting, tooltips.
   Vanilla ES5-ish on purpose — no build step, no bundler, works off file:// and
   GitHub Pages alike, same as the XLALIGA dashboard. */
(function (w) {
  "use strict";

  /* ---- array layouts. These MUST match legion/build_player_data.py ---- */
  var SHOT = { x: 0, y: 1, gy: 2, gz: 3, xg: 4, goal: 5, ot: 6, min: 7, mi: 8, body: 9, sit: 10 };
  var PASS = { x: 0, y: 1, ex: 2, ey: 3, ok: 4, flags: 5, min: 6, mi: 7, xa: 8 };
  var DRIB = { x: 0, y: 1, ok: 2, min: 3, mi: 4 };
  var GK = { x: 0, y: 1, gy: 2, gz: 3, xg: 4, psxg: 5, goal: 6, ot: 7, min: 8, mi: 9 };

  var FLAG = {
    PROG: 1, FINAL3: 2, BOX: 4, KEY: 8, ASSIST: 16,
    SET: 32, CROSS: 64, LONG: 128, SWITCH: 256
  };

  var BODY_HE = ["ימין", "שמאל", "ראש", "אחר", "איסוף"];
  var SIT_HE = ["משחק פתוח", "פנדל", "בעיטה חופשית", "מקרן", "כדור נייח", "מתפרצת", "יציאה"];

  var LEAGUE_HE = {
    "Premier League": "פרמייר ליג", "Championship": "צ׳מפיונשיפ",
    "Serie A": "סריה א׳", "Bundesliga": "בונדסליגה", "Eredivisie": "אריהדיוויזי",
    "Belgian Pro League": "ליגה הבלגית", "Austrian Bundesliga": "ליגה האוסטרית",
    "Ligat haAl": "ליגת העל", "La Liga": "לה ליגה"
  };

  function he(league) { return LEAGUE_HE[league] || league || ""; }

  /* ---- tiny DOM helpers ---- */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function el(tag, cls, html) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html != null) n.innerHTML = html;
    return n;
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function qs(name, dflt) {
    var m = new RegExp("[?&]" + name + "=([^&]*)").exec(w.location.search);
    return m ? decodeURIComponent(m[1]) : dflt;
  }
  function num(v, d) {
    if (v == null || isNaN(v)) return "—";
    return Number(v).toFixed(d == null ? 0 : d);
  }

  /* ---- data loading ----
     Season files are plain <script> assignments, so we inject a tag and wait for
     onload rather than fetch(): that is what keeps the site working when it is
     opened as a local file, where fetch() would be blocked by CORS. */
  var loaded = {};
  function loadScript(src) {
    if (loaded[src]) return loaded[src];
    loaded[src] = new Promise(function (res, rej) {
      var s = document.createElement("script");
      s.src = src;
      s.onload = function () { res(true); };
      s.onerror = function () { res(false); };   // a missing season is not fatal
      document.head.appendChild(s);
    });
    return loaded[src];
  }

  function seasonKey(slug, season) { return slug + "|" + season; }

  function loadSeason(slug, season, base) {
    var key = seasonKey(slug, season);
    if (w.LEG.seasons && w.LEG.seasons[key]) return Promise.resolve(w.LEG.seasons[key]);
    return loadScript((base || "") + "data/" + slug + "/" + season + ".js").then(function () {
      return (w.LEG.seasons || {})[key] || null;
    });
  }

  function peerKey(league, season) {
    return league.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") + "_" + season;
  }

  function loadPeers(league, season, base) {
    var key = peerKey(league, season);
    if (w.LEG.peers && w.LEG.peers[key]) return Promise.resolve(w.LEG.peers[key]);
    return loadScript((base || "") + "data/_peers/" + key + ".js").then(function () {
      return (w.LEG.peers || {})[key] || null;
    });
  }

  /* ---- chrome ---- */
  function topbar(active) {
    var nav = [["index.html", "בית"], ["compare.html", "השוואה"]];
    var h = '<div class="brand">LIGYO<span>NERIM</span><small>אנליטיקת הלגיונרים הישראלים</small></div><nav class="topnav">';
    nav.forEach(function (n) {
      h += '<a href="' + n[0] + '"' + (n[0] === active ? ' class="on"' : "") + ">" + n[1] + "</a>";
    });
    return h + "</nav>";
  }

  function demoBanner(index) {
    if (!index || !index.demo) return "";
    var what = index.mixed ? "חלק מהנתונים באתר הם נתוני הדגמה" : "כל הנתונים באתר הם נתוני הדגמה";
    return '<div class="banner"><span>⚠</span><div><b>' + what + "</b> — הם נוצרו סינתטית כדי " +
      "שאפשר יהיה לראות את האתר לפני הסריקה הראשונה, והם אינם מתארים את מה שהשחקנים עשו בפועל. " +
      "להחלפה בנתונים אמיתיים הריצו במחשב עם כרום: <code>py legion/scrape_whoscored.py --all --season " +
      esc(index.current_season) + "</code> ואחריו <code>py legion/build_player_data.py</code>.</div></div>";
  }

  function provBadge(prov) {
    return prov && prov.indexOf("demo") === 0 ? '<span class="badge-demo">נתוני הדגמה</span>' : "";
  }

  /* ---- tooltip ---- */
  var tip = null;
  function tooltip() {
    if (!tip) { tip = el("div", "tooltip"); document.body.appendChild(tip); }
    return tip;
  }
  function bindTips(root) {
    var t = tooltip();
    root.addEventListener("mousemove", function (ev) {
      var n = ev.target.closest ? ev.target.closest("[data-tip]") : null;
      if (!n) { t.classList.remove("on"); return; }
      t.innerHTML = n.getAttribute("data-tip");
      t.classList.add("on");
      var pad = 14, W = t.offsetWidth, H = t.offsetHeight;
      var x = ev.clientX + pad, y = ev.clientY + pad;
      if (x + W > w.innerWidth - 8) x = ev.clientX - W - pad;
      if (y + H > w.innerHeight - 8) y = ev.clientY - H - pad;
      t.style.left = x + "px";
      t.style.top = y + "px";
    });
    root.addEventListener("mouseleave", function () { t.classList.remove("on"); });
  }

  w.LEG = w.LEG || {};
  w.LEG.core = {
    SHOT: SHOT, PASS: PASS, DRIB: DRIB, GK: GK, FLAG: FLAG,
    BODY_HE: BODY_HE, SIT_HE: SIT_HE, he: he,
    $: $, $$: $$, el: el, esc: esc, qs: qs, num: num,
    loadSeason: loadSeason, loadPeers: loadPeers, loadScript: loadScript,
    topbar: topbar, demoBanner: demoBanner, provBadge: provBadge, bindTips: bindTips
  };
})(window);
