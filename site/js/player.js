/* The per-player season dashboard.

   One page serves all four players; `?p=<slug>&s=<season>` picks the view. A single
   match filter (`state.mi`, -1 for the whole season) drives every map at once, which
   is what makes "per match / per season" one control instead of three. The keeper
   gets a different set of panels entirely — see renderGK. */
(function (w) {
  "use strict";
  var C = w.LEG.core, P = w.LEG.pitch;
  var state = { slug: null, season: null, data: null, index: null, mi: -1,
                passMode: "all", passView: "arrows", shotMode: "all" };

  /* ---------- header ---------- */
  function spellsLine(d) {
    return d.spells.map(function (s) {
      var t = C.esc(s.club) + " · " + C.he(s.league);
      return s.note ? t + " (" + C.esc(s.note) + ")" : t;
    }).join("  →  ");
  }

  function header() {
    var d = state.data, p = state.index.players.filter(function (x) { return x.slug === state.slug; })[0];
    var seasons = p.seasons.map(function (s) { return s.season; });
    var opts = seasons.map(function (s) {
      return '<option value="' + s + '"' + (s === state.season ? " selected" : "") + ">עונת " + s + "</option>";
    }).join("");
    var others = state.index.players.filter(function (x) { return x.slug !== state.slug; })
      .map(function (x) {
        return '<a class="chip ghost" href="player.html?p=' + x.slug + "&s=" + state.season + '">' +
          C.esc(x.short_he) + "</a>";
      }).join("");
    return '<div class="card" style="--pc:' + d.accent + '">' +
      '<div style="display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start">' +
      "<div><h2 style=\"font-size:26px\">" + C.esc(d.name_he) + C.provBadge(d.provenance) + "</h2>" +
      '<div class="sub">' + C.esc(d.pos_he) + " · " + C.esc(d.name_en) + "</div>" +
      '<div style="font-size:14px;color:var(--ink-dim)">' + spellsLine(d) + "</div></div>" +
      '<div style="margin-inline-start:auto;display:flex;gap:8px;flex-wrap:wrap;align-items:center">' +
      '<select id="seasonSel">' + opts + "</select>" +
      '<a class="chip ghost" href="compare.html?p=' + state.slug + "&s=" + state.season + '">השוואה ←</a>' +
      "</div></div>" +
      '<div class="controls" style="margin-block:14px 0">' +
      '<span style="font-size:12.5px;color:var(--ink-faint)">מעבר ללגיונר:</span>' + others + "</div></div>";
  }

  /* ---------- KPI strip ---------- */
  function kpi(label, value, hl, delta) {
    return '<div class="kpi' + (hl ? " hl" : "") + '"><b>' + value + "</b><span>" + label + "</span>" +
      (delta || "") + "</div>";
  }

  function kpis() {
    var t = state.data.totals, gk = t.gk;
    var out = [];
    out.push(kpi("הופעות", t.apps));
    out.push(kpi("דקות", t.minutes));
    if (state.data.role === "GK") {
      out.push(kpi("שערים שספג", gk.conceded));
      out.push(kpi("הצלות", gk.saves, true));
      out.push(kpi("אחוז הצלות", C.num(gk.save_pct, 1) + "%"));
      out.push(kpi("שערים נקיים", gk.clean_sheets));
      out.push(kpi("PSxG", C.num(gk.psxg, 2)));
      var gp = gk.goals_prevented;
      out.push(kpi("שערים שנמנעו", (gp > 0 ? "+" : "") + C.num(gp, 2), true,
        '<div class="delta ' + (gp >= 0 ? "up" : "down") + '">' +
        (gp >= 0 ? "מעל הצפי" : "מתחת לצפי") + "</div>"));
    } else {
      out.push(kpi("שערים", t.goals, true));
      out.push(kpi("בישולים", t.assists, true));
      out.push(kpi("xG", C.num(t.xg, 2), false, deltaTag(t.goals - t.xg)));
      out.push(kpi("xA", C.num(t.xa, 2), false, deltaTag(t.assists - t.xa)));
      out.push(kpi("בעיטות", t.shots));
      out.push(kpi("מסירות מפתח", t.key_passes));
      out.push(kpi("דיוק מסירה", C.num(t.pass_pct, 1) + "%"));
      out.push(kpi("דריבלים", t.dribbles_ok + "/" + t.dribbles));
    }
    if (t.rating) out.push(kpi("דירוג ממוצע", C.num(t.rating, 2)));
    return '<div class="kpi-row">' + out.join("") + "</div>";
  }

  function deltaTag(diff) {
    var s = (diff > 0 ? "+" : "") + C.num(diff, 2);
    return '<div class="delta ' + (diff >= 0 ? "up" : "down") + '">' + s + " מול הצפי</div>";
  }

  /* ---------- filtering ---------- */
  function inMatch(row, idx) { return state.mi < 0 || row[idx] === state.mi; }

  function passes() {
    var F = C.FLAG, K = C.PASS, m = state.passMode;
    return state.data.passes.filter(function (r) {
      if (!inMatch(r, K.mi)) return false;
      if (m === "ok") return r[K.ok] === 1;
      if (m === "prog") return r[K.ok] === 1 && (r[K.flags] & F.PROG);
      if (m === "final3") return r[K.ok] === 1 && (r[K.flags] & F.FINAL3);
      if (m === "box") return r[K.ok] === 1 && (r[K.flags] & F.BOX);
      if (m === "fail") return r[K.ok] === 0;
      return true;
    });
  }

  function creators() {
    var F = C.FLAG, K = C.PASS;
    return state.data.passes.filter(function (r) {
      return inMatch(r, K.mi) && (r[K.flags] & (F.KEY | F.ASSIST));
    });
  }

  function shots() {
    var K = C.SHOT, m = state.shotMode;
    return state.data.shots.filter(function (r) {
      if (!inMatch(r, K.mi)) return false;
      if (m === "goal") return r[K.goal] === 1;
      if (m === "ot") return r[K.ot] === 1;
      if (m === "box") return r[K.x] >= 83;
      return true;
    });
  }

  function matchLabel(mi) {
    if (mi < 0) return "כל העונה";
    var m = state.data.matches[mi];
    return (m.home ? "מול " : "בחוץ מול ") + m.opp + " (" + m.date + ")";
  }

  /* ---------- pass map ---------- */
  function passMap() {
    var K = C.PASS, F = C.FLAG, rows = passes(), body;
    if (state.passView === "heat") {
      body = P.heat(rows.map(function (r) { return [r[K.x], r[K.y]]; }));
    } else {
      body = rows.map(function (r) {
        var ok = r[K.ok] === 1, key = r[K.flags] & (F.KEY | F.ASSIST);
        var col = key ? "#f59e0b" : (ok ? "#22c55e" : "#ef4444");
        return P.arrow([r[K.x], r[K.y], r[K.ex], r[K.ey]], {
          color: col, opacity: ok ? (rows.length > 700 ? .3 : .5) : .35,
          width: key ? .5 : .26, small: true,
          tip: "דקה " + r[K.min] + " · " + (ok ? "הושלמה" : "אבודה") +
            (r[K.flags] & F.PROG ? " · מתקדמת" : "") + (key ? " · מסירת מפתח" : "") +
            " · " + matchName(r[K.mi])
        });
      }).join("");
    }
    var ok = rows.filter(function (r) { return r[K.ok] === 1; }).length;
    var prog = rows.filter(function (r) { return r[K.flags] & F.PROG; }).length;
    return {
      svg: P.svg({ crop: "full", body: body }),
      note: rows.length + " מסירות · " + ok + " הושלמו (" +
        C.num(100 * ok / Math.max(rows.length, 1), 1) + "%) · " + prog + " מתקדמות"
    };
  }

  function matchName(mi) {
    var m = state.data.matches[mi];
    return m ? m.opp : "";
  }

  /* ---------- shot map ---------- */
  function shotMap() {
    var K = C.SHOT, rows = shots();
    var body = rows.map(function (r) {
      var xg = r[K.xg], goal = r[K.goal] === 1, ot = r[K.ot] === 1;
      var rr = 0.7 + Math.sqrt(xg) * 3.4;
      return P.dot(r[K.x], r[K.y], rr, {
        fill: goal ? "#22c55e" : (ot ? "rgba(245,158,11,.5)" : "rgba(148,163,184,.22)"),
        stroke: goal ? "#bbf7d0" : (ot ? "#f59e0b" : "#64748b"),
        sw: goal ? .5 : .3, filter: goal,
        tip: "דקה " + r[K.min] + " · xG " + C.num(xg, 2) + " · " +
          (goal ? "שער" : ot ? "למסגרת" : "החטאה") + " · " + C.BODY_HE[r[K.body]] +
          " · " + C.SIT_HE[r[K.sit]] + " · מול " + matchName(r[K.mi])
      });
    }).join("");
    var marks = rows.filter(function (r) { return r[K.gy] >= 0; }).map(function (r) {
      return {
        gy: r[K.gy], gz: r[K.gz] < 0 ? 2 : r[K.gz], r: 0.6 + Math.sqrt(r[K.xg]) * 2.2,
        fill: r[K.goal] === 1 ? "#22c55e" : "#f59e0b",
        tip: "דקה " + r[K.min] + " · xG " + C.num(r[K.xg], 2) + " · " +
          (r[K.goal] === 1 ? "שער" : "הצלה/החטאה")
      };
    });
    var sum = rows.reduce(function (a, r) { return a + r[K.xg]; }, 0);
    var goals = rows.filter(function (r) { return r[K.goal] === 1; }).length;
    return {
      svg: P.svg({ crop: "att", body: body }), goal: P.goalSvg(marks),
      note: rows.length + " בעיטות · " + C.num(sum, 2) + " xG · " + goals + " שערים · " +
        C.num(sum / Math.max(rows.length, 1), 3) + " xG לבעיטה",
      chart: cumulativeChart(rows, K)
    };
  }

  /* Cumulative xG against actual goals, in match order. The gap between the two
     lines is the whole "over/under-performing" story in one picture. */
  function cumulativeChart(rows, K) {
    if (!rows.length) return "";
    var byMatch = {}, order = [];
    rows.forEach(function (r) {
      var mi = r[K.mi];
      if (!byMatch[mi]) { byMatch[mi] = { xg: 0, g: 0 }; order.push(mi); }
      byMatch[mi].xg += r[K.xg];
      byMatch[mi].g += r[K.goal];
    });
    order.sort(function (a, b) { return a - b; });
    var wpx = 100, hpx = 34, cx = 0, cg = 0, ptsX = [], ptsG = [];
    var maxV = 0;
    order.forEach(function (mi) { maxV += Math.max(byMatch[mi].xg, byMatch[mi].g); });
    var total = order.reduce(function (a, mi) { return a + Math.max(byMatch[mi].xg, byMatch[mi].g); }, 0.01);
    var scale = Math.max(order.reduce(function (a, mi) { return a + byMatch[mi].xg; }, 0),
      order.reduce(function (a, mi) { return a + byMatch[mi].g; }, 0), 1);
    order.forEach(function (mi, i) {
      cx += byMatch[mi].xg; cg += byMatch[mi].g;
      var px = order.length === 1 ? wpx : i / (order.length - 1) * wpx;
      ptsX.push(px.toFixed(2) + "," + (hpx - cx / scale * hpx).toFixed(2));
      ptsG.push(px.toFixed(2) + "," + (hpx - cg / scale * hpx).toFixed(2));
    });
    return '<div class="pitch-wrap" style="margin-block-start:10px">' +
      '<svg viewBox="-2 -3 104 ' + (hpx + 8) + '" style="background:#0d1422">' +
      '<polyline points="' + ptsG.join(" ") + '" fill="none" stroke="#22c55e" stroke-width="0.9"/>' +
      '<polyline points="' + ptsX.join(" ") + '" fill="none" stroke="#f59e0b" stroke-width="0.9" stroke-dasharray="2 1.4"/>' +
      '<text x="0" y="' + (hpx + 5) + '" font-size="2.6" fill="var(--ink-faint)">תחילת העונה</text>' +
      '<text x="100" y="' + (hpx + 5) + '" font-size="2.6" fill="var(--ink-faint)" text-anchor="end">סוף העונה</text>' +
      "</svg></div>" +
      '<div class="legend"><span><i style="background:#22c55e"></i>שערים בפועל ' + C.num(cg, 0) +
      '</span><span><i style="background:#f59e0b"></i>xG מצטבר ' + C.num(cx, 2) + "</span></div>";
  }

  /* ---------- chance creation ---------- */
  function chanceMap() {
    var K = C.PASS, F = C.FLAG, rows = creators();
    var body = rows.map(function (r) {
      var assist = r[K.flags] & F.ASSIST, xa = r[K.xa];
      return P.arrow([r[K.x], r[K.y], r[K.ex], r[K.ey]], {
        color: assist ? "#22c55e" : "#38bdf8",
        width: 0.2 + Math.sqrt(xa) * 0.85, opacity: assist ? .95 : .55,
        tip: "דקה " + r[K.min] + " · xA " + C.num(xa, 3) + " · " +
          (assist ? "בישול" : "מסירת מפתח") +
          (r[K.flags] & F.CROSS ? " · הרמה" : "") + " · מול " + matchName(r[K.mi])
      });
    }).join("") + rows.map(function (r) {
      return P.dot(r[K.ex], r[K.ey], 0.35 + Math.sqrt(r[K.xa]) * 1.5, {
        fill: (r[K.flags] & F.ASSIST) ? "rgba(34,197,94,.55)" : "rgba(56,189,248,.3)",
        stroke: (r[K.flags] & F.ASSIST) ? "#22c55e" : "#38bdf8", sw: .2
      });
    }).join("");
    var xa = rows.reduce(function (a, r) { return a + r[K.xa]; }, 0);
    var assists = rows.filter(function (r) { return r[K.flags] & F.ASSIST; }).length;
    // season xA counts EVERY completed pass, not just the key ones drawn here
    var seasonXa = state.data.passes.filter(function (r) { return inMatch(r, K.mi); })
      .reduce(function (a, r) { return a + r[K.xa]; }, 0);
    return {
      svg: P.svg({ crop: "full", body: body }),
      note: rows.length + " מסירות מפתח · " + assists + " בישולים · " +
        C.num(xa, 2) + " xA במסירות האלה · " + C.num(seasonXa, 2) + " xA בכל המסירות"
    };
  }

  /* ---------- keeper panels ---------- */
  function gkMap() {
    var K = C.GK, rows = state.data.gk.filter(function (r) { return inMatch(r, K.mi); });
    var faced = rows.filter(function (r) { return r[K.ot] === 1 || r[K.goal] === 1; });
    var body = faced.map(function (r) {
      var goal = r[K.goal] === 1;
      return P.dot(r[K.x], r[K.y], 0.5 + Math.sqrt(r[K.psxg]) * 2.1, {
        fill: goal ? "rgba(239,68,68,.55)" : "rgba(34,197,94,.35)",
        stroke: goal ? "#ef4444" : "#22c55e", sw: .35, filter: goal,
        tip: "דקה " + r[K.min] + " · PSxG " + C.num(r[K.psxg], 2) + " · xG " + C.num(r[K.xg], 2) +
          " · " + (goal ? "שער" : "הצלה") + " · מול " + matchName(r[K.mi])
      });
    }).join("");
    var marks = faced.filter(function (r) { return r[K.gy] >= 0; }).map(function (r) {
      return {
        gy: r[K.gy], gz: r[K.gz] < 0 ? 2 : r[K.gz], r: 0.6 + Math.sqrt(r[K.psxg]) * 2.4,
        fill: r[K.goal] === 1 ? "#ef4444" : "#22c55e",
        tip: "PSxG " + C.num(r[K.psxg], 2) + " · " + (r[K.goal] === 1 ? "שער" : "הצלה")
      };
    });
    var ps = faced.reduce(function (a, r) { return a + r[K.psxg]; }, 0);
    var ga = faced.filter(function (r) { return r[K.goal] === 1; }).length;
    return {
      svg: P.svg({ crop: "half", body: body, caption: "השער שעליו הוא שומר ←" }),
      goal: P.goalSvg(marks),
      note: faced.length + " בעיטות למסגרת · " + ga + " ספג · " + C.num(ps, 2) +
        " PSxG · " + (ps - ga >= 0 ? "+" : "") + C.num(ps - ga, 2) + " שערים שנמנעו"
    };
  }

  function gkDistribution() {
    var K = C.PASS, all = state.data.passes.filter(function (r) { return inMatch(r, K.mi); });
    var m = state.passMode;
    var rows = all.filter(function (r) {
      if (m === "long") return (r[K.flags] & C.FLAG.LONG) !== 0;
      if (m === "short") return (r[K.flags] & C.FLAG.LONG) === 0;
      if (m === "fail") return r[K.ok] === 0;
      if (m === "ok") return r[K.ok] === 1;
      return true;
    });
    var long = rows.filter(function (r) { return r[K.flags] & C.FLAG.LONG; });
    var body = rows.map(function (r) {
      var ok = r[K.ok] === 1, isLong = r[K.flags] & C.FLAG.LONG;
      return P.arrow([r[K.x], r[K.y], r[K.ex], r[K.ey]], {
        color: ok ? (isLong ? "#38bdf8" : "#22c55e") : "#ef4444",
        opacity: ok ? .45 : .4, width: isLong ? .34 : .24, small: true,
        tip: "דקה " + r[K.min] + " · " + (isLong ? "מסירה ארוכה" : "מסירה קצרה") + " · " +
          (ok ? "הושלמה" : "אבודה")
      });
    }).join("");
    var okLong = long.filter(function (r) { return r[K.ok] === 1; }).length;
    var okAll = rows.filter(function (r) { return r[K.ok] === 1; }).length;
    return {
      svg: P.svg({ crop: "full", body: body }),
      note: rows.length + " מסירות · דיוק כללי " + C.num(100 * okAll / Math.max(rows.length, 1), 1) +
        "% · ארוכות " + long.length + " בדיוק " + C.num(100 * okLong / Math.max(long.length, 1), 1) + "%"
    };
  }

  /* ---------- match table ---------- */
  function matchTable() {
    var d = state.data, gkMode = d.role === "GK";
    var head = gkMode
      ? ["תאריך", "יריב", "מסגרת", "תוצאה", "דק׳", "ספג", "הצלות", "PSxG", "דירוג"]
      : ["תאריך", "יריב", "מסגרת", "תוצאה", "דק׳", "ש׳", "ב׳", "xG", "xA", "בע׳", "מפ׳", "דירוג"];
    var rows = d.matches.map(function (m, i) {
      var cells = gkMode
        ? [m.date, (m.home ? "" : "@ ") + m.opp, C.he(m.comp), m.score, m.min, m.ga, m.sv,
           C.num(m.psxg, 2), m.rating == null ? "—" : C.num(m.rating, 2)]
        : [m.date, (m.home ? "" : "@ ") + m.opp, C.he(m.comp), m.score, m.min, m.g, m.a,
           C.num(m.xg, 2), C.num(m.xa, 2), m.sh, m.kp, m.rating == null ? "—" : C.num(m.rating, 2)];
      return '<tr data-mi="' + i + '"' + (state.mi === i ? ' class="on"' : "") + ">" +
        cells.map(function (c, ci) {
          return "<td" + (ci >= 3 ? ' class="num"' : "") + ">" + C.esc(c) + "</td>";
        }).join("") + "</tr>";
    }).join("");
    return '<div class="card"><h2>משחקי העונה</h2>' +
      '<div class="sub">לחיצה על שורה מסננת את כל המפות לאותו משחק; לחיצה חוזרת חוזרת לעונה כולה.</div>' +
      '<div class="tbl-scroll"><table class="data"><thead><tr>' +
      head.map(function (h, i) { return "<th" + (i >= 3 ? ' class="num"' : "") + ">" + h + "</th>"; }).join("") +
      "</tr></thead><tbody>" + rows + "</tbody></table></div></div>";
  }

  /* ---------- assembly ---------- */
  function mapCard(title, sub, obj, controls, extra) {
    return '<div class="card"><h2>' + title + C.provBadge(state.data.provenance) + "</h2>" +
      '<div class="sub">' + sub + "</div>" + (controls || "") +
      '<div class="pitch-wrap">' + obj.svg + "</div>" +
      (extra || "") + '<div class="mapnote">' + obj.note + "</div></div>";
  }

  function passControls(gk) {
    var modes = gk
      ? [["all", "הכול"], ["short", "קצרות"], ["long", "ארוכות"], ["ok", "הושלמו"], ["fail", "אבודות"]]
      : [["all", "הכול"], ["ok", "הושלמו"], ["fail", "אבודות"], ["prog", "מתקדמות"],
         ["final3", "לשליש אחרון"], ["box", "לרחבה"]];
    var views = [["arrows", "חיצים"], ["heat", "מפת חום"]];
    return '<div class="controls">' +
      modes.map(function (m) {
        return '<button class="chip' + (state.passMode === m[0] ? " on" : "") +
          '" data-pass="' + m[0] + '">' + m[1] + "</button>";
      }).join("") + '<span style="width:10px"></span>' +
      (gk ? "" : views.map(function (v) {
        return '<button class="chip ghost' + (state.passView === v[0] ? " on" : "") +
          '" data-passview="' + v[0] + '">' + v[1] + "</button>";
      }).join("")) + "</div>";
  }

  function shotControls() {
    var modes = [["all", "כל הבעיטות"], ["ot", "למסגרת"], ["goal", "שערים"], ["box", "מתוך הרחבה"]];
    return '<div class="controls">' + modes.map(function (m) {
      return '<button class="chip' + (state.shotMode === m[0] ? " on" : "") +
        '" data-shot="' + m[0] + '">' + m[1] + "</button>";
    }).join("") + "</div>";
  }

  function goalPanel(html, caption) {
    return '<div style="margin-block-start:12px"><div class="sub" style="margin:0 0 6px">' + caption +
      '</div><div class="pitch-wrap" style="max-width:420px;margin-inline:auto">' + html + "</div></div>";
  }

  function render() {
    var d = state.data, scope = matchLabel(state.mi);
    var html = header() + '<div style="margin-block:16px">' + kpis() + "</div>";

    if (d.role === "GK") {
      var g = gkMap(), dist = gkDistribution();
      html += '<div class="grid cols-2">' +
        mapCard("מפת הבעיטות שהתקבלו", "כל בעיטה למסגרת שהשוער התמודד איתה — " + scope +
          ". גודל הסמן הוא ה־PSxG, כלומר כמה הבעיטה שווה אחרי שיצאה מהרגל.", g, "",
          goalPanel(g.goal, "לאן נכנס הכדור: ירוק הצלה, אדום שער") +
          '<div class="legend"><span><i style="background:rgba(34,197,94,.6)"></i>הצלה</span>' +
          '<span><i style="background:rgba(239,68,68,.6)"></i>שער שנספג</span></div>') +
        mapCard("מפת החלוקה מהשער", "כל מסירה של השוער — " + scope + ".", dist, passControls(true),
          '<div class="legend"><span><i style="background:#22c55e"></i>קצרה מוצלחת</span>' +
          '<span><i style="background:#38bdf8"></i>ארוכה</span>' +
          '<span><i style="background:#ef4444"></i>אבודה</span></div>') +
        "</div>";
    } else {
      var pm = passMap(), sm = shotMap(), cm = chanceMap();
      html += '<div class="grid cols-2">' +
        mapCard("מפת מסירות", "כל מסירה — " + scope + ".", pm, passControls(),
          '<div class="legend"><span><i style="background:#22c55e"></i>הושלמה</span>' +
          '<span><i style="background:#ef4444"></i>אבודה</span>' +
          '<span><i style="background:#f59e0b"></i>מסירת מפתח</span></div>') +
        mapCard("מפת בעיטות עם xG", "גודל הסמן הוא ה־xG של הבעיטה — " + scope + ".", sm,
          shotControls(),
          goalPanel(sm.goal, "לאן הלכו הבעיטות שהגיעו לקו השער") + sm.chart) +
        "</div>" +
        '<div style="margin-block-start:16px">' +
        mapCard("מפת יצירת מצבים עם xA", "רק מסירות שהובילו לבעיטה או לשער — " + scope +
          ". עובי החץ והנקודה בסוף הם ה־xA של אותה מסירה.", cm, "",
          '<div class="legend"><span><i style="background:#22c55e"></i>בישול</span>' +
          '<span><i style="background:#38bdf8"></i>מסירת מפתח</span></div>') +
        "</div>";
    }

    html += '<div style="margin-block-start:16px">' + matchTable() + "</div>";
    var root = C.$("#app");
    root.innerHTML = html;
    wire();
  }

  function wire() {
    var sel = C.$("#seasonSel");
    if (sel) sel.onchange = function () {
      w.location.search = "?p=" + state.slug + "&s=" + this.value;
    };
    C.$$("[data-pass]").forEach(function (b) {
      b.onclick = function () { state.passMode = b.getAttribute("data-pass"); render(); };
    });
    C.$$("[data-passview]").forEach(function (b) {
      b.onclick = function () { state.passView = b.getAttribute("data-passview"); render(); };
    });
    C.$$("[data-shot]").forEach(function (b) {
      b.onclick = function () { state.shotMode = b.getAttribute("data-shot"); render(); };
    });
    C.$$("tr[data-mi]").forEach(function (tr) {
      tr.onclick = function () {
        var mi = parseInt(tr.getAttribute("data-mi"), 10);
        state.mi = state.mi === mi ? -1 : mi;
        render();
      };
    });
  }

  /* ---------- boot ---------- */
  function boot() {
    var idx = w.LEG.index;
    C.$("#topbar").innerHTML = C.topbar("");
    C.$("#banner").innerHTML = C.demoBanner(idx);
    state.index = idx;
    state.slug = C.qs("p", idx.players[0].slug);
    var p = idx.players.filter(function (x) { return x.slug === state.slug; })[0];
    if (!p) { C.$("#app").innerHTML = '<div class="empty">שחקן לא מוכר.</div>'; return; }
    var have = p.seasons.map(function (s) { return s.season; });
    state.season = C.qs("s", have[0]);
    if (have.indexOf(state.season) < 0) state.season = have[0];
    if (!state.season) {
      C.$("#app").innerHTML = '<div class="empty">אין עדיין נתונים לשחקן הזה. הריצו את הצינור.</div>';
      return;
    }
    document.title = p.name_he + " — עונת " + state.season + " | LIGYONERIM";
    C.loadSeason(state.slug, state.season).then(function (d) {
      if (!d) { C.$("#app").innerHTML = '<div class="empty">קובץ העונה לא נטען.</div>'; return; }
      state.data = d;
      render();
      C.bindTips(document.body);
    });
  }

  if (document.readyState !== "loading") boot();
  else document.addEventListener("DOMContentLoaded", boot);
})(window);
