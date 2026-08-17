/* The hub: four player cards for the chosen season, plus a career timeline strip.
   Renders entirely from data/_index.js — no season file is fetched until you open
   a player, which keeps the landing page instant no matter how many seasons exist. */
(function (w) {
  "use strict";
  var C = w.LEG.core;
  var state = { season: null };

  function seasonRow(p, season) {
    var got = p.seasons.filter(function (s) { return s.season === season; })[0];
    return got || null;
  }

  function card(p) {
    var s = seasonRow(p, state.season);
    var club = (s && s.clubs.length) ? s.clubs.join(" → ")
      : (p.timeline.filter(function (t) { return t.season === state.season; })
          .map(function (t) { return t.club; }).join(" → ") || "—");
    var league = s && s.leagues.length ? C.he(s.leagues[0]) : "";
    var kpis;
    if (!s) {
      kpis = '<div class="kpis"><div style="grid-column:1/-1"><b>—</b><span>אין נתונים לעונה זו</span></div></div>';
    } else if (p.role === "GK" && s.gk) {
      kpis = '<div class="kpis">' +
        box(s.apps, "הופעות") + box(s.gk.clean_sheets, "שער נקי") +
        box(s.gk.saves, "הצלות") + box(C.num(s.gk.save_pct, 0) + "%", "הצלות %") + "</div>";
    } else {
      kpis = '<div class="kpis">' +
        box(s.apps, "הופעות") + box(s.goals, "שערים") +
        box(s.assists, "בישולים") + box(C.num(s.xg + s.xa, 1), "xG+xA") + "</div>";
    }
    return '<a class="card pcard" style="--pc:' + p.accent + '" href="player.html?p=' + p.slug +
      "&s=" + state.season + '">' +
      '<div class="who"><span class="name">' + C.esc(p.name_he) + '</span><span class="pos">' +
      C.esc(p.pos_he) + "</span>" + (s ? C.provBadge(s.provenance) : "") + "</div>" +
      '<div class="club">' + C.esc(club) + (league ? " · " + C.esc(league) : "") + "</div>" +
      kpis + "</a>";
  }

  function box(v, label) {
    return "<div><b>" + C.esc(v) + "</b><span>" + label + "</span></div>";
  }

  function timeline(idx) {
    var rows = idx.players.map(function (p) {
      var items = p.timeline.map(function (t) {
        return "<li><b>" + t.season + "</b> — " + C.esc(t.club) + " · " + C.he(t.league) +
          (t.note ? " · " + C.esc(t.note) : "") + "</li>";
      }).join("");
      return '<div class="card" style="--pc:' + p.accent + '"><h3>' + C.esc(p.name_he) + "</h3>" +
        '<ul class="timeline" style="margin:0;padding-inline-start:18px">' + items + "</ul></div>";
    }).join("");
    return '<h2 style="margin-block:26px 12px;font-size:18px">מסלול הקריירה</h2>' +
      '<div class="grid cols-4">' + rows + "</div>";
  }

  function render() {
    var idx = w.LEG.index;
    var seasons = idx.all_seasons.filter(function (s) {
      return idx.players.some(function (p) { return seasonRow(p, s); });
    });
    if (!seasons.length) seasons = idx.all_seasons;
    if (seasons.indexOf(state.season) < 0) state.season = seasons[0];

    var chips = seasons.map(function (s) {
      return '<button class="chip' + (s === state.season ? " on" : "") + '" data-season="' + s + '">' +
        s + "</button>";
    }).join("");

    C.$("#app").innerHTML =
      '<div class="card"><h2>ארבעת הלגיונרים</h2>' +
      '<div class="sub">מעקב עונתי מלא: מפות מסירות, מפות בעיטות עם xG, מפות יצירת מצבים עם xA והשוואה מול שחקנים אחרים. בחרו עונה ואז שחקן.</div>' +
      '<div class="controls" style="margin:0">' + chips +
      '<a class="chip ghost" href="compare.html" style="margin-inline-start:auto">מסך השוואה ←</a></div></div>' +
      '<div class="grid cols-4" style="margin-block-start:16px">' +
      idx.players.map(card).join("") + "</div>" +
      timeline(idx);

    C.$$("[data-season]").forEach(function (b) {
      b.onclick = function () { state.season = b.getAttribute("data-season"); render(); };
    });
  }

  function boot() {
    var idx = w.LEG.index;
    C.$("#topbar").innerHTML = C.topbar("index.html");
    C.$("#banner").innerHTML = C.demoBanner(idx);
    state.season = idx.current_season;
    render();
  }

  if (document.readyState !== "loading") boot();
  else document.addEventListener("DOMContentLoaded", boot);
})(window);
