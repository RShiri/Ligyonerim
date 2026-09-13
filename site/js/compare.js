/* The comparison view.

   Three reference groups, all per 90 minutes and all expressed as percentiles inside
   the chosen group — a raw per-90 number means little across leagues, a percentile
   against people who played the same fixtures means a lot:

     חברים לקבוצה   — team-mates in the same season
     אותה עמדה בליגה — every player of the same position group in the peer pool
     לגיונר מול לגיונר — two of ours side by side, same season

   The peer pool is built from the matches we scraped, so its coverage is stated
   openly under the radar instead of being passed off as league-wide truth. */
(function (w) {
  "use strict";
  var C = w.LEG.core;

  var METRICS = [
    { k: "goals", he: "שערים" },
    { k: "xg", he: "xG" },
    { k: "assists", he: "בישולים" },
    { k: "xa", he: "xA" },
    { k: "shots", he: "בעיטות" },
    { k: "key_passes", he: "מסירות מפתח" },
    { k: "dribbles_ok", he: "דריבלים מוצלחים" },
    { k: "passes", he: "מסירות" }
  ];

  var state = { slug: null, season: null, group: "position", other: null, data: null, peers: null };

  function pctile(values, v) {
    if (!values.length) return 0;
    var below = 0;
    values.forEach(function (x) { if (x < v) below++; });
    return Math.round(100 * below / values.length);
  }

  /* The league and club the season's DATA belongs to: the competition and club that
     appear most in the match table. A season with two spells (Villarreal then
     Fiorentina) may have matches from only one of them, and the peer pool has to be
     the one those matches were played in — not whichever spell the timeline lists last. */
  function mostCommon(rows, key) {
    var n = {}, best = null;
    rows.forEach(function (m) {
      var v = m[key];
      if (!v) return;
      n[v] = (n[v] || 0) + 1;
      if (best === null || n[v] > n[best]) best = v;
    });
    return best;
  }
  function dataLeague(d) {
    return mostCommon(d.matches || [], "comp") ||
      (d.spells.length ? d.spells[d.spells.length - 1].league : null);
  }
  function dataClub(d) {
    return mostCommon(d.matches || [], "club") ||
      (d.spells.length ? d.spells[d.spells.length - 1].club : null);
  }

  function poolFor(d, peers) {
    if (!peers) return { rows: [], label: "אין מאגר השוואה לליגה הזו" };
    var club = dataClub(d);
    if (state.group === "team") {
      return {
        rows: peers.players.filter(function (r) { return r.team === club; }),
        label: "חברים לקבוצה ב" + C.esc(club || "")
      };
    }
    var mine = myPos(d);
    return {
      rows: peers.players.filter(function (r) { return r.pos === mine; }),
      label: "שחקנים באותה עמדה (" + posHe(mine) + ") ב" + C.he(peers.league)
    };
  }

  function myPos(d) {
    return d.role === "GK" ? "GK" : (d.role === "AM" ? "ATT" : "ATT");
  }

  function posHe(g) {
    return { GK: "שוער", DEF: "הגנה", MID: "קישור", ATT: "התקפה" }[g] || g;
  }

  function radar(rows, mine, size) {
    // pad the viewBox rather than shrinking the plot: the axis labels sit outside the
    // outer ring and Hebrew labels are wide, so without the margin they get clipped
    var pad = size * 0.24;
    var n = METRICS.length, cx = size / 2, cy = size / 2, R = size * 0.34;
    function pt(i, t) {
      var a = -Math.PI / 2 + i * 2 * Math.PI / n;
      return [(cx + Math.cos(a) * R * t).toFixed(1), (cy + Math.sin(a) * R * t).toFixed(1)];
    }
    var rings = [0.25, 0.5, 0.75, 1].map(function (t) {
      var p = [];
      for (var i = 0; i < n; i++) p.push(pt(i, t).join(","));
      return '<polygon points="' + p.join(" ") + '" fill="none" stroke="var(--line)" stroke-width="0.8"/>';
    }).join("");
    var spokes = "", labels = "";
    for (var i = 0; i < n; i++) {
      var e = pt(i, 1), lp = pt(i, 1.19);
      spokes += '<line x1="' + cx + '" y1="' + cy + '" x2="' + e[0] + '" y2="' + e[1] +
        '" stroke="var(--line)" stroke-width="0.6"/>';
      labels += '<text x="' + lp[0] + '" y="' + lp[1] + '" font-size="9" fill="var(--ink-dim)" ' +
        'text-anchor="middle" dominant-baseline="middle">' + METRICS[i].he + "</text>";
    }
    var poly = mine.map(function (v, i) { return pt(i, Math.max(v, 2) / 100).join(","); }).join(" ");
    var dots = mine.map(function (v, i) {
      var p = pt(i, Math.max(v, 2) / 100);
      return '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="2.6" fill="var(--accent)" data-tip="' +
        METRICS[i].he + ": אחוזון " + v + '"></circle>';
    }).join("");
    return '<div class="pitch-wrap"><svg viewBox="' + (-pad) + " " + (-pad * 0.6) + " " +
      (size + pad * 2) + " " + (size + pad * 1.2) + '">' + rings + spokes +
      '<polygon points="' + poly + '" fill="rgba(34,197,94,.22)" stroke="var(--accent)" stroke-width="1.6"/>' +
      dots + labels + "</svg></div>";
  }

  function bars(pcts, mineVals, poolLabel) {
    return METRICS.map(function (m, i) {
      var p = pcts[i], cls = p >= 66 ? "" : (p >= 33 ? "mid" : "low");
      return '<div class="barrow"><span>' + m.he + '</span>' +
        '<span class="bar"><i class="' + cls + '" style="width:' + p + '%"></i></span>' +
        '<span class="val">' + C.num(mineVals[i], 2) + "</span></div>";
    }).join("") +
      '<div class="mapnote">העמודה הימנית היא הערך ל־90 דקות; אורך הפס הוא האחוזון מול ' +
      poolLabel + ".</div>";
  }

  function h2h(a, b) {
    var rows = METRICS.map(function (m) {
      var va = a.totals.per90[m.k] || 0, vb = b.totals.per90[m.k] || 0;
      var tot = va + vb || 1, wa = Math.round(100 * va / tot);
      // the bar is forced back to RTL so the first player's segment grows from the
      // right, on the same side as his number — under the sheet's default ltr bar
      // direction the segments would sit opposite their own labels
      return '<div class="barrow" style="grid-template-columns:60px 1fr 60px">' +
        '<span class="val">' + C.num(va, 2) + "</span>" +
        '<span class="bar" style="display:flex;direction:rtl"><i style="width:' + wa + "%;background:" + a.accent +
        '"></i><i style="width:' + (100 - wa) + "%;background:" + b.accent + '"></i></span>' +
        '<span class="val">' + C.num(vb, 2) + "</span></div>" +
        '<div style="text-align:center;font-size:12px;color:var(--ink-faint);margin-block-end:8px">' +
        m.he + "</div>";
    }).join("");
    return '<div class="card"><h2>' + C.esc(a.name_he) + " מול " + C.esc(b.name_he) + "</h2>" +
      '<div class="sub">כל המספרים ל־90 דקות, עונת ' + a.season + ".</div>" +
      '<div class="legend" style="margin-block:0 14px"><span><i style="background:' + a.accent +
      '"></i>' + C.esc(a.name_he) + " · " + C.esc(dataClub(a) || "") + "</span>" +
      '<span><i style="background:' + b.accent + '"></i>' + C.esc(b.name_he) + " · " +
      C.esc(dataClub(b) || "") + "</span></div>" + rows + "</div>";
  }

  function render() {
    var d = state.data;
    var idx = w.LEG.index;
    var players = idx.players.map(function (p) {
      return '<option value="' + p.slug + '"' + (p.slug === state.slug ? " selected" : "") + ">" +
        C.esc(p.name_he) + "</option>";
    }).join("");
    var seasons = (idx.players.filter(function (p) { return p.slug === state.slug; })[0] || {}).seasons || [];
    var seasonOpts = seasons.map(function (s) {
      return '<option value="' + s.season + '"' + (s.season === state.season ? " selected" : "") + ">" +
        s.season + "</option>";
    }).join("");
    var groups = [["position", "מול אותה עמדה בליגה"], ["team", "מול חברים לקבוצה"],
                  ["h2h", "לגיונר מול לגיונר"]];
    var others = idx.players.filter(function (p) { return p.slug !== state.slug; })
      .map(function (p) {
        return '<option value="' + p.slug + '"' + (p.slug === state.other ? " selected" : "") + ">" +
          C.esc(p.name_he) + "</option>";
      }).join("");

    var head = '<div class="card"><h2>השוואה</h2>' +
      '<div class="sub">כל המדדים ל־90 דקות. באחוזונים, ערך גבוה תמיד טוב יותר.</div>' +
      '<div class="controls" style="margin:0">' +
      '<label class="field">שחקן <select id="pSel">' + players + "</select></label>" +
      '<label class="field">עונה <select id="sSel">' + seasonOpts + "</select></label>" +
      groups.map(function (g) {
        return '<button class="chip' + (state.group === g[0] ? " on" : "") + '" data-group="' + g[0] + '">' +
          g[1] + "</button>";
      }).join("") +
      (state.group === "h2h" ? '<label class="field">מול <select id="oSel">' + others + "</select></label>" : "") +
      "</div></div>";

    if (!d) { C.$("#app").innerHTML = head + '<div class="empty">אין נתונים לעונה הזו.</div>'; wire(); return; }

    if (state.group === "h2h") {
      C.loadSeason(state.other, state.season).then(function (b) {
        C.$("#app").innerHTML = head + (b ? h2h(d, b) :
          '<div class="empty">אין לשחקן השני נתונים בעונת ' + state.season + ".</div>");
        wire();
        C.bindTips(document.body);
      });
      return;
    }

    var pool = poolFor(d, state.peers);
    var mineVals = METRICS.map(function (m) { return d.totals.per90[m.k] || 0; });
    var pcts = METRICS.map(function (m, i) {
      var vals = pool.rows.map(function (r) { return (r.per90 || {})[m.k] || 0; });
      return pctile(vals, mineVals[i]);
    });
    var cov = state.peers
      ? (state.peers.matches ? "מבוסס על " + state.peers.matches + " משחקים שנסרקו · " : "") +
        pool.rows.length + " שחקנים במאגר · מינימום " + state.peers.min_minutes + " דקות"
      : "אין מאגר";

    C.$("#app").innerHTML = head +
      '<div class="grid cols-2" style="margin-block-start:16px">' +
      '<div class="card"><h2>פרופיל אחוזונים' + C.provBadge(d.provenance) + "</h2>" +
      '<div class="sub">' + C.esc(pool.label) + "</div>" + radar(pool.rows, pcts, 260) +
      '<div class="mapnote">' + C.esc(cov) + "</div></div>" +
      '<div class="card"><h2>מדד מול מדד</h2><div class="sub">' + C.esc(d.name_he) + " · עונת " +
      state.season + "</div>" + bars(pcts, mineVals, C.esc(pool.label)) + "</div></div>";
    wire();
    C.bindTips(document.body);
  }

  function wire() {
    var p = C.$("#pSel"), s = C.$("#sSel"), o = C.$("#oSel");
    if (p) p.onchange = function () { state.slug = this.value; load(); };
    if (s) s.onchange = function () { state.season = this.value; load(); };
    if (o) o.onchange = function () { state.other = this.value; render(); };
    C.$$("[data-group]").forEach(function (b) {
      b.onclick = function () { state.group = b.getAttribute("data-group"); render(); };
    });
  }

  function load() {
    var idx = w.LEG.index;
    var p = idx.players.filter(function (x) { return x.slug === state.slug; })[0];
    var have = (p.seasons || []).map(function (x) { return x.season; });
    if (have.indexOf(state.season) < 0) state.season = have[0];
    if (!state.season) { state.data = null; render(); return; }
    C.loadSeason(state.slug, state.season).then(function (d) {
      state.data = d;
      if (!d) { render(); return; }
      var league = dataLeague(d);
      if (!league) { state.peers = null; render(); return; }
      C.loadPeers(league, state.season).then(function (pool) {
        state.peers = pool;
        render();
      });
    });
  }

  function boot() {
    var idx = w.LEG.index;
    C.$("#topbar").innerHTML = C.topbar("compare.html");
    C.$("#banner").innerHTML = C.demoBanner(idx);
    state.slug = C.qs("p", idx.players[0].slug);
    state.season = C.qs("s", idx.current_season);
    state.other = idx.players.filter(function (p) { return p.slug !== state.slug; })[0].slug;
    load();
  }

  if (document.readyState !== "loading") boot();
  else document.addEventListener("DOMContentLoaded", boot);
})(window);
