#!/usr/bin/env python3
"""Generate a clearly-flagged DEMO dataset so the site is usable before any scrape.

This exists for one reason: the pipeline's real input is a browser scrape of
WhoScored, which needs Chrome and a network path to that site. Until someone runs
it, every map on the site would be empty and there would be no way to tell a broken
build from an unscraped one.

So we synthesise a season per player with the right *shape* — a left-footed winger's
passes cluster on the right half-space and his shots come from the left side of the
box, a keeper faces shots from across the area, a number 10 passes from the middle —
and stamp every file with `provenance: "demo"`. `build_index.py` turns that into the
site's red banner, and every panel carries a "נתוני הדגמה" badge. Nothing here is a
claim about how these players actually played.

Deterministic: seeded off the player slug and season, so re-running produces an
identical dataset and git stays quiet.

    py legion/make_demo_data.py                    # all players, last 3 seasons
    py legion/make_demo_data.py --seasons 2026-27
"""
from __future__ import annotations

import argparse
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from legion import players as reg
from legion import build_player_data as bpd
from legion import xg_model as xm

OPPONENTS = {
    "Premier League": ["Arsenal", "Liverpool", "Manchester City", "Chelsea", "Everton",
                       "Newcastle United", "Aston Villa", "Brighton", "Fulham",
                       "Brentford", "Wolves", "Nottingham Forest"],
    "Championship": ["Leeds United", "Norwich City", "Middlesbrough", "Coventry City",
                     "Watford", "Sunderland", "Millwall", "Stoke City", "Hull City"],
    "Serie A": ["Inter", "Milan", "Juventus", "Napoli", "Roma", "Lazio", "Atalanta",
                "Torino", "Bologna", "Udinese"],
    "Bundesliga": ["Bayern Munich", "Borussia Dortmund", "RB Leipzig", "Leverkusen",
                   "Eintracht Frankfurt", "Stuttgart", "Werder Bremen", "Mainz"],
    "Eredivisie": ["PSV", "Feyenoord", "AZ Alkmaar", "Twente", "Utrecht", "Sparta",
                   "Go Ahead Eagles", "Heerenveen", "NEC"],
    "Belgian Pro League": ["Club Brugge", "Anderlecht", "Genk", "Gent", "Antwerp",
                           "Standard Liege", "Cercle Brugge", "Charleroi"],
    "Austrian Bundesliga": ["Sturm Graz", "Rapid Wien", "Austria Wien", "LASK",
                            "Wolfsberger AC", "Hartberg", "Austria Klagenfurt"],
    "Ligat haAl": ["Maccabi Tel Aviv", "Maccabi Haifa", "Hapoel Beer Sheva",
                   "Beitar Jerusalem", "Hapoel Tel Aviv", "Ashdod", "Netanya"],
}


def _rng(slug, season):
    return random.Random(f"{slug}|{season}")


def _flank(role, foot):
    """Which side of the pitch this player lives on, as a y-centre in 0-100."""
    if role == "GK":
        return 50.0
    return 70.0 if foot == "left" else 30.0    # inverted winger cuts in from his side


def _demo_match_events(rng, role, foot, minutes):
    """One match's worth of events for the player, in xg_model's dict shape."""
    yc = _flank(role, foot)
    shots, passes, dribbles, gk = [], [], [], []
    scale = minutes / 90.0

    if role == "GK":
        for _ in range(int(rng.gauss(38, 7) * scale)):
            x = min(max(rng.gauss(28, 16), 2), 60)
            y = min(max(rng.gauss(50, 20), 3), 97)
            ex = min(max(x + abs(rng.gauss(28, 20)), 5), 99)
            ey = min(max(rng.gauss(50, 26), 2), 98)
            ok = rng.random() < (0.86 if ex - x < 35 else 0.42)
            quals = set()
            flags = xm.pass_flags({}, x, y, ex, ey, quals)
            xa = xm._XA.estimate_xa(x, y, ex, ey, quals) if ok else 0.0
            passes.append(dict(x=x, y=y, ex=ex, ey=ey, ok=ok, flags=flags,
                               minute=rng.randint(1, max(minutes, 1)), xa=xa))
        for _ in range(int(rng.gauss(4.2, 1.8) * scale)):
            x = min(max(rng.gauss(84, 8), 60), 99)
            y = min(max(rng.gauss(50, 12), 12), 88)
            on_t = rng.random() < 0.62
            gy = min(max(rng.gauss(50, 3.4), 44), 56) if on_t else None
            gz = max(0.0, min(rng.gauss(14, 11), 42)) if on_t else None
            base = _shot_xg_shape(x, y)
            ps = xm.psxg(base, gy, gz, on_t)
            # a shot becomes a goal at roughly its own post-shot value — which is what
            # PSxG means, and it keeps the demo keeper's "goals prevented" near zero
            # instead of drifting to an absurd number
            goal = on_t and rng.random() < min(ps * 1.05, 0.92)
            gk.append(dict(x=x, y=y, gy=gy, gz=gz, xg=base, psxg=ps, goal=goal,
                           on_target=on_t, minute=rng.randint(1, max(minutes, 1)),
                           body="right", situation="open"))
        return shots, passes, dribbles, gk

    n_pass = int(rng.gauss(46 if role == "AM" else 34, 9) * scale)
    for _ in range(max(n_pass, 4)):
        x = min(max(rng.gauss(62 if role == "AM" else 66, 17), 5), 97)
        y = min(max(rng.gauss(yc, 19 if role == "AM" else 14), 3), 97)
        fwd = rng.random() < 0.62
        ex = min(max(x + (abs(rng.gauss(13, 11)) if fwd else -abs(rng.gauss(9, 8))), 3), 99)
        ey = min(max(y + rng.gauss(0, 16), 2), 98)
        ok = rng.random() < (0.72 if ex > 80 else 0.87)
        quals = set()
        if ok and ex > 82 and abs(ey - 50) < 22 and rng.random() < 0.16:
            quals.add("KeyPass")
            if rng.random() < 0.14:
                quals.add("IntentionalGoalAssist")
        if rng.random() < 0.07:
            quals.add("Cross")
        flags = xm.pass_flags({}, x, y, ex, ey, quals)
        xa = xm._XA.estimate_xa(x, y, ex, ey, quals) if ok else 0.0
        passes.append(dict(x=x, y=y, ex=ex, ey=ey, ok=ok, flags=flags,
                           minute=rng.randint(1, max(minutes, 1)), xa=xa))

    for _ in range(int(rng.gauss(2.4, 1.3) * scale)):
        x = min(max(rng.gauss(84, 8), 62), 98)
        y = min(max(rng.gauss(50 + (yc - 50) * 0.45, 11), 14), 86)
        base = _shot_xg_shape(x, y)
        on_t = rng.random() < 0.42 + base
        goal = on_t and rng.random() < min(base * 2.6, 0.5)
        gy = min(max(rng.gauss(50, 3.6), 44), 56) if on_t else None
        gz = max(0.0, min(rng.gauss(16, 12), 44)) if on_t else None
        shots.append(dict(x=x, y=y, gy=gy, gz=gz, xg=base, goal=goal, on_target=on_t,
                          minute=rng.randint(1, max(minutes, 1)),
                          body=("left" if foot == "left" else "right"),
                          situation="open", big=base > 0.25))

    for _ in range(int(rng.gauss(3.1, 1.6) * scale)):
        dribbles.append(dict(x=min(max(rng.gauss(72, 13), 30), 96),
                             y=min(max(rng.gauss(yc, 13), 4), 96),
                             ok=rng.random() < 0.48,
                             minute=rng.randint(1, max(minutes, 1))))
    return shots, passes, dribbles, gk


def _shot_xg_shape(x, y):
    """A plausible xG for a synthetic shot from its location alone.

    Deliberately NOT the real model: the real one needs a full event context that a
    synthetic point doesn't have, and running it on fabricated coordinates would
    dress made-up numbers in the calibrated model's authority. This is a transparent
    distance/angle curve, and it only ever feeds demo files.
    """
    dx = (100.0 - x) * 1.05
    dy = abs(y - 50.0) * 0.68
    dist = math.hypot(dx, dy)
    ang = math.atan2(7.32 * dx, max(dx * dx + dy * dy - (7.32 / 2) ** 2, 1e-6))
    p = 1.0 / (1.0 + math.exp(-(-0.9 - 0.11 * dist + 2.2 * ang)))
    return round(min(max(p, 0.01), 0.85), 4)


def build_demo(slug, season):
    p = reg.PLAYERS[slug]
    spells = reg.spells_in(slug, season)
    if not spells:
        return None
    rng = _rng(slug, season)
    role, foot = p["role"], p["foot"]

    matches, shots, passes, dribs, gks = [], [], [], [], []
    tot = dict(apps=0, minutes=0, goals=0, assists=0, xg=0.0, xa=0.0, shots=0,
               sot=0, key_passes=0, passes=0, passes_ok=0, dribbles=0,
               dribbles_ok=0, saves=0, conceded=0, psxg=0.0, clean_sheets=0,
               high_claims=0, sweeps=0, rating_sum=0.0, rating_n=0)

    n_matches = rng.randint(24, 34)
    per_spell = max(1, n_matches // len(spells))
    mi = 0
    month, day = 8, 12
    for spell in spells:
        pool = OPPONENTS.get(spell["league"], ["Opponent A", "Opponent B", "Opponent C"])
        for _ in range(per_spell):
            minutes = rng.choice([90, 90, 90, 90, 78, 65, 61, 45, 30, 22]) \
                if role != "GK" else rng.choice([90, 90, 90, 90, 90, 0])
            if minutes == 0:
                continue
            s, pa, dr, g = _demo_match_events(rng, role, foot, minutes)
            opp = rng.choice(pool)
            hg, ag = rng.randint(0, 3), rng.randint(0, 3)
            month += 1 if rng.random() < 0.25 else 0
            day = day + rng.randint(3, 9)
            if day > 28:
                day -= 28
                month += 1
            yr = int(season[:4]) + (1 if month > 12 else 0)
            mth = month - 12 if month > 12 else month
            rating = round(min(max(rng.gauss(7.0, 0.55), 5.2), 9.4), 2)

            goals = sum(1 for x in s if x["goal"])
            assists = sum(1 for x in pa if x["flags"] & xm.F_ASSIST)
            conceded = sum(1 for x in g if x["goal"])
            saves = sum(1 for x in g if x["on_target"] and not x["goal"])

            matches.append({
                "id": f"demo-{slug}-{season}-{mi}", "date": f"{yr}-{mth:02d}-{day:02d}",
                "opp": opp, "club": spell["club"], "home": 1 if rng.random() < 0.5 else 0,
                "score": f"{hg} : {ag}", "comp": spell["league"], "min": minutes,
                "g": goals, "a": assists,
                "xg": round(sum(x["xg"] for x in s), 2),
                "xa": round(sum(x["xa"] for x in pa), 2),
                "sh": len(s), "kp": sum(1 for x in pa if x["flags"] & xm.F_KEY),
                "pass": len(pa), "pass_ok": sum(1 for x in pa if x["ok"]),
                "sv": saves, "ga": conceded,
                "psxg": round(sum(x["psxg"] for x in g), 2), "rating": rating,
            })

            for x in s:
                shots.append([round(x["x"], 1), round(x["y"], 1),
                              x["gy"] if x["gy"] is not None else -1,
                              x["gz"] if x["gz"] is not None else -1,
                              round(x["xg"], 4), 1 if x["goal"] else 0,
                              1 if x["on_target"] else 0, x["minute"], mi,
                              bpd.BODY_CODE.get(x["body"], 3),
                              bpd.SIT_CODE.get(x["situation"], 0)])
            for x in pa:
                passes.append([round(x["x"], 1), round(x["y"], 1), round(x["ex"], 1),
                               round(x["ey"], 1), 1 if x["ok"] else 0, x["flags"],
                               x["minute"], mi, round(x["xa"], 4)])
            for x in dr:
                dribs.append([round(x["x"], 1), round(x["y"], 1),
                              1 if x["ok"] else 0, x["minute"], mi])
            for x in g:
                gks.append([round(x["x"], 1), round(x["y"], 1),
                            x["gy"] if x["gy"] is not None else -1,
                            x["gz"] if x["gz"] is not None else -1,
                            round(x["xg"], 4), round(x["psxg"], 4),
                            1 if x["goal"] else 0, 1 if x["on_target"] else 0,
                            x["minute"], mi])

            tot["apps"] += 1
            tot["minutes"] += minutes
            tot["goals"] += goals
            tot["assists"] += assists
            tot["shots"] += len(s)
            tot["sot"] += sum(1 for x in s if x["on_target"])
            tot["xg"] += sum(x["xg"] for x in s)
            tot["xa"] += sum(x["xa"] for x in pa)
            tot["key_passes"] += sum(1 for x in pa if x["flags"] & xm.F_KEY)
            tot["passes"] += len(pa)
            tot["passes_ok"] += sum(1 for x in pa if x["ok"])
            tot["dribbles"] += len(dr)
            tot["dribbles_ok"] += sum(1 for x in dr if x["ok"])
            tot["saves"] += saves
            tot["conceded"] += conceded
            tot["psxg"] += sum(x["psxg"] for x in g)
            tot["high_claims"] += rng.randint(0, 3) if role == "GK" else 0
            tot["sweeps"] += rng.randint(0, 2) if role == "GK" else 0
            tot["clean_sheets"] += 1 if role == "GK" and conceded == 0 else 0
            tot["rating_sum"] += rating
            tot["rating_n"] += 1
            mi += 1

    doc = bpd._finish(p, season, tot, matches, shots, passes, dribs, gks,
                      provenance="demo")
    path = bpd.write(slug, season, doc)
    print(f"  {p['name_en']:16s} {season}: {tot['apps']:2d} matches, "
          f"{len(shots):3d} shots, {len(passes):5d} passes → {path}   [DEMO]")
    return doc


def build_demo_peers(season):
    """A peer pool matching the demo seasons, so the compare page has something to
    rank against. Same flag, same caveat."""
    import json
    out_dir = os.path.join(ROOT, "site", "data", "_peers")
    os.makedirs(out_dir, exist_ok=True)
    made = 0
    for slug in reg.ORDER:
        for spell in reg.spells_in(slug, season):
            league = spell["league"]
            key = _slug(league) + "_" + season
            path = os.path.join(out_dir, key + ".js")
            if os.path.exists(path):
                continue
            rng = random.Random(f"peers|{league}|{season}")
            pool = OPPONENTS.get(league, [])[:] + [spell["club"]]
            rows = []
            for team in pool:
                for i in range(rng.randint(9, 13)):
                    grp = ["GK", "DEF", "DEF", "DEF", "MID", "MID", "MID",
                           "ATT", "ATT", "ATT"][i % 10]
                    mins = rng.randint(500, 3000)
                    base = {"GK": 0.0, "DEF": 0.06, "MID": 0.12, "ATT": 0.34}[grp]
                    g90 = max(0.0, rng.gauss(base, base * 0.6 + 0.03))
                    a90 = max(0.0, rng.gauss(base * 0.7, 0.09))
                    rows.append({
                        "id": f"demo{len(rows)}", "name": f"{team} #{i + 1}",
                        "team": team, "pos": grp, "minutes": mins,
                        "apps": mins // 78,
                        "goals": int(g90 * mins / 90), "assists": int(a90 * mins / 90),
                        "xg": round(g90 * mins / 90 * rng.uniform(0.75, 1.3), 2),
                        "xa": round(a90 * mins / 90 * rng.uniform(0.7, 1.35), 2),
                        "per90": {
                            "goals": round(g90, 3), "assists": round(a90, 3),
                            "xg": round(max(0.0, rng.gauss(g90, 0.08)), 3),
                            "xa": round(max(0.0, rng.gauss(a90, 0.07)), 3),
                            "shots": round(max(0.1, rng.gauss(base * 6 + 0.5, 0.6)), 3),
                            "key_passes": round(max(0.0, rng.gauss(base * 4 + 0.4, 0.5)), 3),
                            "dribbles_ok": round(max(0.0, rng.gauss(base * 3, 0.5)), 3),
                            "passes": round(max(8.0, rng.gauss(45, 14)), 2),
                            "pass_pct": round(min(max(rng.gauss(83, 6), 55), 96), 1),
                        },
                    })
            doc = {"league": league, "season": season, "matches": 0,
                   "teams": sorted(set(pool)), "min_minutes": 450,
                   "provenance": "demo", "players": rows}
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("window.LEG=window.LEG||{};window.LEG.peers=window.LEG.peers||{};\n")
                fh.write("window.LEG.peers[" + json.dumps(key) + "]=")
                json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
                fh.write(";\n")
            print(f"  {league:22s} {season}: {len(rows):3d} peers → "
                  f"{os.path.relpath(path, ROOT)}   [DEMO]")
            made += 1
    return made


def _slug(s):
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def main():
    ap = argparse.ArgumentParser(description="Generate the flagged demo dataset")
    ap.add_argument("--seasons", help="comma-separated; default: three most recent")
    ap.add_argument("--player")
    a = ap.parse_args()
    seasons = (a.seasons.split(",") if a.seasons else reg.all_seasons()[:3])
    print("Generating DEMO data — every file is stamped provenance=demo\n")
    for slug in ([a.player] if a.player else reg.ORDER):
        print(reg.PLAYERS[slug]["name_en"])
        for season in seasons:
            build_demo(slug, season)
    print()
    for season in seasons:
        build_demo_peers(season)


if __name__ == "__main__":
    main()
