/* SVG pitch + goal-frame renderers.

   Coordinates in the data are raw WhoScored units: x 0-100 along the pitch, y 0-100
   across it, always oriented so the player attacks towards x=100. We draw onto a
   105x68 metre canvas, and flip y (svgY = (100-y)*0.68) so that the y=0 touchline
   sits at the bottom the way a pitch diagram is normally read.

   The wrapper element is forced to direction:ltr in the stylesheet — the pitch is a
   physical object, not text, and mirroring it under RTL would put the goal we attack
   on the wrong side. */
(function (w) {
  "use strict";
  var L = 105, W = 68;

  function X(x) { return x * L / 100; }
  function Y(y) { return (100 - y) * W / 100; }

  function esc(s) { return w.LEG.core.esc(s); }

  /* ---- pitch outline ---- */
  function frame(x0, x1) {
    var p = [], line = 'stroke="var(--pitch-line)" fill="none" stroke-width="0.35"';
    p.push('<rect x="0" y="0" width="' + L + '" height="' + W + '" rx="1.2" ' + line + ' />');
    p.push('<line x1="' + L / 2 + '" y1="0" x2="' + L / 2 + '" y2="' + W + '" ' + line + ' />');
    p.push('<circle cx="' + L / 2 + '" cy="' + W / 2 + '" r="9.15" ' + line + ' />');
    p.push('<circle cx="' + L / 2 + '" cy="' + W / 2 + '" r="0.5" fill="var(--pitch-line)" />');
    // boxes, both ends
    [0, 1].forEach(function (side) {
      var sx = side ? L - 16.5 : 0, s6 = side ? L - 5.5 : 0;
      p.push('<rect x="' + sx + '" y="' + (W / 2 - 20.16) + '" width="16.5" height="40.32" ' + line + ' />');
      p.push('<rect x="' + s6 + '" y="' + (W / 2 - 9.16) + '" width="5.5" height="18.32" ' + line + ' />');
      p.push('<circle cx="' + (side ? L - 11 : 11) + '" cy="' + W / 2 + '" r="0.5" fill="var(--pitch-line)" />');
      var gx = side ? L : 0, dir = side ? -1 : 1;
      p.push('<path d="M ' + (gx + dir * 16.5) + ' ' + (W / 2 - 7.3) +
        ' a 9.15 9.15 0 0 ' + (side ? 1 : 0) + ' 0 14.6" ' + line + ' />');
      p.push('<rect x="' + (side ? L : -1.4) + '" y="' + (W / 2 - 3.66) +
        '" width="1.4" height="7.32" fill="var(--pitch-line)" opacity=".8" />');
    });
    return p.join("");
  }

  /**
   * Build a pitch SVG.
   * opts: { crop: "full"|"att"|"half", body: string (svg markup), h: extra height }
   *   crop "att"  — attacking third onwards (x 50..105), for shot maps
   *   crop "half" — attacking half
   */
  function svg(opts) {
    opts = opts || {};
    var x0 = opts.crop === "att" ? 52 : (opts.crop === "half" ? L / 2 : 0);
    var vb = [x0 - 1.5, -1.5, L - x0 + 3, W + 3].join(" ");
    var cap = opts.caption == null ? "כיוון ההתקפה ←" : opts.caption;
    return '<svg viewBox="' + vb + '" preserveAspectRatio="xMidYMid meet" role="img">' +
      '<defs><filter id="glow"><feGaussianBlur stdDeviation="0.7" result="b"/>' +
      '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' +
      // markerUnits="userSpaceOnUse" keeps the arrow head a fixed size instead of
      // scaling with stroke-width — otherwise a thick xA arrow grows a head the size
      // of the penalty spot
      '<marker id="arw" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="1.5" markerHeight="1.5" ' +
      'markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="context-stroke"/></marker>' +
      '<marker id="arwf" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="0.9" markerHeight="0.9" ' +
      'markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="context-stroke"/></marker></defs>' +
      frame(x0) + (opts.body || "") +
      (cap ? '<text x="' + (L - 2) + '" y="' + (W - 1.6) + '" text-anchor="end" font-size="2.1" ' +
        'fill="var(--ink-faint)" opacity=".75">' + esc(cap) + "</text>" : "") + "</svg>";
  }

  /* ---- marks ---- */
  function arrow(a, opts) {
    var col = opts.color, wgt = opts.width || 0.32;
    return '<line x1="' + X(a[0]).toFixed(2) + '" y1="' + Y(a[1]).toFixed(2) +
      '" x2="' + X(a[2]).toFixed(2) + '" y2="' + Y(a[3]).toFixed(2) +
      '" stroke="' + col + '" stroke-width="' + wgt + '" stroke-linecap="round"' +
      ' marker-end="url(#' + (opts.small ? "arwf" : "arw") + ')"' +
      ' opacity="' + (opts.opacity || .75) + '"' +
      (opts.tip ? ' data-tip="' + esc(opts.tip) + '"' : "") + "></line>";
  }

  function dot(x, y, r, opts) {
    return '<circle cx="' + X(x).toFixed(2) + '" cy="' + Y(y).toFixed(2) + '" r="' + r.toFixed(2) +
      '" fill="' + (opts.fill || "none") + '" stroke="' + (opts.stroke || "none") +
      '" stroke-width="' + (opts.sw || .35) + '" opacity="' + (opts.opacity == null ? .95 : opts.opacity) + '"' +
      (opts.filter ? ' filter="url(#glow)"' : "") +
      (opts.tip ? ' data-tip="' + esc(opts.tip) + '"' : "") + "></circle>";
  }

  /* ---- heat map ----
     A coarse grid (default 12x8 cells) with a fixed green ramp. Deliberately not a
     smooth KDE: with a few hundred events per season a smoothed surface invents
     structure that isn't in the data. */
  function heat(points, opts) {
    opts = opts || {};
    var nx = opts.nx || 14, ny = opts.ny || 9, g = [], max = 0, i;
    for (i = 0; i < nx * ny; i++) g.push(0);
    points.forEach(function (p) {
      var cx = Math.min(nx - 1, Math.max(0, Math.floor(p[0] / 100 * nx)));
      var cy = Math.min(ny - 1, Math.max(0, Math.floor(p[1] / 100 * ny)));
      g[cy * nx + cx]++;
    });
    g.forEach(function (v) { if (v > max) max = v; });
    if (!max) return "";
    var out = [], cw = L / nx, ch = W / ny;
    for (var yy = 0; yy < ny; yy++) {
      for (var xx = 0; xx < nx; xx++) {
        var v = g[yy * nx + xx];
        if (!v) continue;
        var t = Math.pow(v / max, 0.6);
        out.push('<rect x="' + (xx * cw).toFixed(2) + '" y="' + (W - (yy + 1) * ch).toFixed(2) +
          '" width="' + cw.toFixed(2) + '" height="' + ch.toFixed(2) +
          '" fill="rgba(34,197,94,' + (t * 0.55).toFixed(3) + ')"' +
          ' data-tip="' + v + " פעולות" + '"></rect>');
      }
    }
    return out.join("");
  }

  /* ---- goal frame (for shot placement / keeper maps) ----
     WhoScored GoalMouthY runs across the goal with the posts at 45.2 / 54.8, and
     GoalMouthZ is height with the crossbar at 38. Shots without those qualifiers
     never reached the line and are not drawn here. */
  var GY0 = 41.0, GY1 = 59.0, GZTOP = 50.0;
  function goalSvg(marks) {
    var gw = 60, gh = 26, ground = gh - 2;
    function gx(gy) { return (Math.min(Math.max(gy, GY0), GY1) - GY0) / (GY1 - GY0) * gw; }
    function gz(z) { return ground - Math.min(Math.max(z, 0), GZTOP) / GZTOP * ground; }
    var postL = gx(45.2), postR = gx(54.8), bar = gz(38);
    var s = '<svg viewBox="-2 -2 ' + (gw + 4) + " " + (gh + 4) + '" role="img">';
    s += '<line x1="0" y1="' + ground + '" x2="' + gw + '" y2="' + ground +
      '" stroke="var(--pitch-line)" stroke-width=".4"/>';
    s += '<rect x="' + postL + '" y="' + bar + '" width="' + (postR - postL) + '" height="' + (ground - bar) +
      '" fill="rgba(255,255,255,.03)" stroke="var(--ink-dim)" stroke-width=".55"/>';
    s += (marks || []).map(function (m) {
      return '<circle cx="' + gx(m.gy).toFixed(2) + '" cy="' + gz(m.gz).toFixed(2) + '" r="' +
        (m.r || 0.9).toFixed(2) + '" fill="' + m.fill + '" opacity="' + (m.opacity || .9) + '"' +
        (m.tip ? ' data-tip="' + esc(m.tip) + '"' : "") + "></circle>";
    }).join("");
    return s + "</svg>";
  }

  w.LEG.pitch = { svg: svg, arrow: arrow, dot: dot, heat: heat, goalSvg: goalSvg, X: X, Y: Y, L: L, W: W };
})(window);
