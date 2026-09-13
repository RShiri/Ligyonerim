#!/usr/bin/env python3
"""Raw WhoScored scrapes → the season files the site actually loads.

One output per player-season: `site/data/<slug>/<season>.js`, a single
`window.LEG.seasons["<slug>|<season>"] = {...}` assignment so the page can load it
with a plain <script> tag and still work off file:// (no fetch, no CORS, no server).

Event arrays are packed as fixed-position numeric arrays rather than objects. A
full season for a winger is ~2500 passes; as objects with named keys that is several
megabytes of repeated key names, as arrays it is a few hundred kilobytes and the
whole season loads at once — which is what lets the match filter be instant.

    py legion/build_player_data.py                       # every player, every season
    py legion/build_player_data.py --player gloukh
    py legion/build_player_data.py --player peretz --season 2025-26
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from legion import players as reg
from legion import xg_model as xm

OUT_ROOT = os.path.join(ROOT, "site", "data")

# Array layouts — the site's js/schema.js mirrors these indices. Change one, change both.
SHOT_COLS = "x y gy gz xg goal ot min mi body situation".split()
PASS_COLS = "x y ex ey ok flags min mi xa".split()
DRIB_COLS = "x y ok min mi".split()
GK_COLS = "x y gy gz xg psxg goal ot min mi".split()

BODY_CODE = {"right": 0, "left": 1, "head": 2, "other": 3, "claim": 4}
SIT_CODE = {"open": 0, "penalty": 1, "freekick": 2, "corner": 3, "setpiece": 4,
            "counter": 5, "Claim": 6, "Punch": 6}


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _minutes_played(mcd, pid):
    """Minutes for one player: starters run to the last recorded minute (or their
    sub-off), substitutes from their sub-on. Injury time pushes `end` past 90, which
    is correct — per-90 rates should use the minutes actually on the pitch."""
    end, on, off = 90, None, None
    started = False
    for side in ("home", "away"):
        for p in (mcd.get(side) or {}).get("players", []):
            if p.get("playerId") == pid:
                started = bool(p.get("isFirstEleven"))
    for ev in mcd.get("events", []):
        m = int(ev.get("minute", 0) or 0)
        end = max(end, m)
        if ev.get("playerId") != pid:
            continue
        t = (ev.get("type") or {}).get("displayName")
        if t == "SubstitutionOn":
            on = m
        elif t == "SubstitutionOff":
            off = m
    if started:
        return off if off is not None else end
    if on is not None:
        return max(0, end - on)
    return 0


def _rating(mcd, pid):
    for side in ("home", "away"):
        for p in (mcd.get(side) or {}).get("players", []):
            if p.get("playerId") == pid:
                rd = (p.get("stats") or {}).get("ratings") or {}
                if rd:
                    try:
                        return round(float(list(rd.values())[-1]), 2)
                    except (TypeError, ValueError):
                        return None
    return None


def _side_of(mcd, pid):
    for side in ("home", "away"):
        for p in (mcd.get(side) or {}).get("players", []):
            if p.get("playerId") == pid:
                return side
    return None


def _match_header(mcd, side):
    home = (mcd.get("home") or {}).get("name") or "?"
    away = (mcd.get("away") or {}).get("name") or "?"
    score = mcd.get("score") or mcd.get("ftScore") or ""
    date = (mcd.get("startDate") or mcd.get("startTime") or "")[:10].replace("T", "")
    return dict(date=date, home=home, away=away, score=str(score).strip(),
                club=home if side == "home" else away,
                opp=away if side == "home" else home,
                is_home=side == "home")


def _resolve_pid(mcd, p):
    """Player id inside this match: the registry's id when we have it, otherwise an
    accent-folded name match. Never a fuzzy/partial match — a wrong id would silently
    attribute another player's season to ours."""
    pid = p["ids"].get("whoscored")
    if pid:
        for side in ("home", "away"):
            for row in (mcd.get(side) or {}).get("players", []):
                if row.get("playerId") == pid:
                    return pid
    import unicodedata, re as _re

    def key(s):
        s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
        return _re.sub(r"[^a-z]", "", s.lower())

    want = key(p["name_en"])
    for side in ("home", "away"):
        for row in (mcd.get(side) or {}).get("players", []):
            if key(row.get("name")) == want:
                return row.get("playerId")
    return None


def build(slug, season, quiet=False):
    """Raw WhoScored scrapes under legion/matches/<slug>/<season>/ → one season file."""
    p = reg.load_resolved_ids()[slug]
    raw_dir = reg.raw_dir(slug, season)
    files = sorted(glob.glob(os.path.join(raw_dir, "*.json")))
    if not files:
        if not quiet:
            print(f"  {p['name_en']:16s} {season}: no scraped matches")
        return None

    rows = []
    for path in files:
        mcd = _load(path)
        pid = _resolve_pid(mcd, p)
        if pid is None:
            continue
        side = _side_of(mcd, pid)
        hdr = _match_header(mcd, side)
        lg = (mcd.get("_legion") or {})
        rows.append(dict(
            id=lg.get("match_id") or os.path.basename(path)[:-5],
            sort=(hdr["date"] or "", path), hdr=hdr,
            comp=lg.get("league") or mcd.get("league") or "",
            mins=_minutes_played(mcd, pid), rating=_rating(mcd, pid),
            ex=xm.extract_player(mcd, pid, role=p["role"])))

    doc = assemble(p, season, rows, provenance="whoscored+xg_core_v3")
    path = write(slug, season, doc)
    if not quiet:
        t = doc["totals"]
        print(f"  {p['name_en']:16s} {season}: {t['apps']:2d} matches, "
              f"{len(doc['shots']):3d} shots, {len(doc['passes']):5d} passes → {path}")
    return doc


def assemble(p, season, rows, provenance, spells=None, source=None):
    """Pack per-match extractions into the shipped season document.

    `rows` is one dict per match the player took part in, whatever produced it (the
    raw scrape above, or a sibling site's derived match file in `sync_siblings.py`):

        id      match id (string)
        sort    sort key, (date, tiebreak)
        hdr     dict(date, home, away, score, club, opp, is_home)   — see _match_header
        comp    competition name for the match table
        mins    minutes played
        rating  WhoScored rating or None
        ex      xg_model.extract_player() output: shots/passes/dribbles/gk + tally

    `spells` overrides the registry's season timeline (the sync uses it when a sibling
    shows a club the registry does not list yet); `source` is free-form provenance
    detail (which repo, which commit) carried on the document as-is.
    """
    role = p["role"]
    rows = sorted(rows, key=lambda r: r["sort"])
    matches, shots, passes, dribs, gks = [], [], [], [], []
    tot = dict(apps=0, minutes=0, goals=0, assists=0, xg=0.0, xa=0.0, shots=0,
               sot=0, key_passes=0, passes=0, passes_ok=0, dribbles=0,
               dribbles_ok=0, saves=0, conceded=0, psxg=0.0, clean_sheets=0,
               high_claims=0, sweeps=0, rating_sum=0.0, rating_n=0)

    for mi, row in enumerate(rows):
        hdr, ex, mins, rating = row["hdr"], row["ex"], row["mins"], row["rating"]
        t = ex["tally"]
        matches.append({
            "id": row["id"],
            "date": hdr["date"], "opp": hdr["opp"], "club": hdr["club"],
            "home": 1 if hdr["is_home"] else 0, "score": hdr["score"],
            "comp": row.get("comp") or "",
            "min": mins, "g": t["goals"], "a": t["assists"],
            "xg": round(t["xg"], 2), "xa": round(t["xa"], 2),
            "sh": t["shots"], "kp": t["key_passes"],
            "pass": t["passes"], "pass_ok": t["passes_ok"],
            "sv": t["saves"], "ga": t["conceded"], "psxg": round(t["psxg"], 2),
            "rating": rating,
        })
        for s in ex["shots"]:
            shots.append([round(s["x"], 1), round(s["y"], 1),
                          s["gy"] if s["gy"] is not None else -1,
                          s["gz"] if s["gz"] is not None else -1,
                          round(s["xg"], 4), 1 if s["goal"] else 0,
                          1 if s["on_target"] else 0, s["minute"], mi,
                          BODY_CODE.get(s["body"], 3), SIT_CODE.get(s["situation"], 0)])
        for a in ex["passes"]:
            passes.append([round(a["x"], 1), round(a["y"], 1), round(a["ex"], 1),
                           round(a["ey"], 1), 1 if a["ok"] else 0, a["flags"],
                           a["minute"], mi, round(a["xa"], 4)])
        for d in ex["dribbles"]:
            dribs.append([round(d["x"], 1), round(d["y"], 1),
                          1 if d["ok"] else 0, d["minute"], mi])
        for g in ex["gk"]:
            gks.append([round(g["x"], 1), round(g["y"], 1),
                        g["gy"] if g["gy"] is not None else -1,
                        g["gz"] if g["gz"] is not None else -1,
                        round(g["xg"], 4), round(g["psxg"], 4),
                        1 if g["goal"] else 0, 1 if g["on_target"] else 0,
                        g["minute"], mi])

        tot["apps"] += 1
        tot["minutes"] += mins
        for k_src, k_dst in (("goals", "goals"), ("assists", "assists"),
                             ("shots", "shots"), ("on_target", "sot"),
                             ("key_passes", "key_passes"), ("passes", "passes"),
                             ("passes_ok", "passes_ok"), ("dribbles", "dribbles"),
                             ("dribbles_ok", "dribbles_ok"), ("saves", "saves"),
                             ("conceded", "conceded"), ("high_claims", "high_claims"),
                             ("sweeps", "sweeps")):
            tot[k_dst] += t[k_src]
        tot["xg"] += t["xg"]
        tot["xa"] += t["xa"]
        tot["psxg"] += t["psxg"]
        if role == "GK" and t["conceded"] == 0 and mins >= 60:
            tot["clean_sheets"] += 1
        if rating:
            tot["rating_sum"] += rating
            tot["rating_n"] += 1

    doc = _finish(p, season, tot, matches, shots, passes, dribs, gks,
                  provenance=provenance, spells=spells)
    if source:
        doc["source"] = source
    return doc


def _finish(p, season, tot, matches, shots, passes, dribs, gks, provenance, spells=None):
    """Assemble the shipped document: totals, per-90 rates and the event arrays."""
    if spells is None:
        spells = reg.spells_in(p["slug"], season)
    mins = max(tot["minutes"], 1)
    per90 = {k: round(tot[k] * 90.0 / mins, 3) for k in
             ("goals", "assists", "shots", "key_passes", "dribbles_ok", "saves")}
    per90["xg"] = round(tot["xg"] * 90.0 / mins, 3)
    per90["xa"] = round(tot["xa"] * 90.0 / mins, 3)
    per90["passes"] = round(tot["passes"] * 90.0 / mins, 2)
    totals = {
        "apps": tot["apps"], "minutes": tot["minutes"], "goals": tot["goals"],
        "assists": tot["assists"], "xg": round(tot["xg"], 2), "xa": round(tot["xa"], 2),
        "shots": tot["shots"], "sot": tot["sot"], "key_passes": tot["key_passes"],
        "passes": tot["passes"], "passes_ok": tot["passes_ok"],
        "pass_pct": round(100.0 * tot["passes_ok"] / max(tot["passes"], 1), 1),
        "dribbles": tot["dribbles"], "dribbles_ok": tot["dribbles_ok"],
        "rating": round(tot["rating_sum"] / tot["rating_n"], 2) if tot["rating_n"] else None,
        "per90": per90,
    }
    if p["role"] == "GK":
        faced = tot["saves"] + tot["conceded"]
        totals["gk"] = {
            "saves": tot["saves"], "conceded": tot["conceded"],
            "psxg": round(tot["psxg"], 2),
            "goals_prevented": round(tot["psxg"] - tot["conceded"], 2),
            "save_pct": round(100.0 * tot["saves"] / max(faced, 1), 1),
            "clean_sheets": tot["clean_sheets"], "high_claims": tot["high_claims"],
            "sweeps": tot["sweeps"],
        }
    return {
        "slug": p["slug"], "season": season, "role": p["role"],
        "name_he": p["name_he"], "name_en": p["name_en"], "accent": p["accent"],
        "pos_he": p["pos_he"], "provenance": provenance,
        "spells": [{k: sp.get(k) for k in ("club", "league", "country", "from", "to", "note")}
                   for sp in spells],
        "totals": totals, "matches": matches,
        "shots": shots, "passes": passes, "dribbles": dribs, "gk": gks,
    }


def write(slug, season, doc):
    out_dir = os.path.join(OUT_ROOT, slug)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{season}.js")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("window.LEG=window.LEG||{};window.LEG.seasons=window.LEG.seasons||{};\n")
        fh.write("window.LEG.seasons[" + json.dumps(f"{slug}|{season}") + "]=")
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write(";\n")
    return os.path.relpath(path, ROOT)


def main():
    ap = argparse.ArgumentParser(description="Build the site's season files")
    ap.add_argument("--player")
    ap.add_argument("--season")
    a = ap.parse_args()
    for slug in ([a.player] if a.player else reg.ORDER):
        print(reg.PLAYERS[slug]["name_en"])
        for season in ([a.season] if a.season else reg.seasons_of(slug)):
            build(slug, season)


if __name__ == "__main__":
    main()
