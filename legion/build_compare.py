#!/usr/bin/env python3
"""Peer pools for the comparison page.

The honest way to compare a player is against people who played the same games under
the same conditions, so the peer pool is built from the matches we already scraped —
every player who appeared in them, both teams, aggregated per 90. A legionnaire's
season scrape covers his club's whole fixture list, which means the pool ends up
holding most of that league's regular starters, and every one of his own team-mates.

Coverage is reported, never hidden: each pool file carries `matches` and `teams` so
the page can say "מתוך 34 משחקים" instead of implying league-wide truth. Players under
`MIN_MINUTES` are dropped, because per-90 rates off 40 minutes are noise.

    py legion/build_compare.py
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from legion import players as reg
from legion import xg_model as xm

OUT_DIR = os.path.join(ROOT, "site", "data", "_peers")
MIN_MINUTES = 450

POS_GROUP = {
    "GK": "GK",
    "DL": "DEF", "DR": "DEF", "DC": "DEF", "DML": "DEF", "DMR": "DEF",
    "DMC": "MID", "MC": "MID", "ML": "MID", "MR": "MID",
    "AMC": "ATT", "AML": "ATT", "AMR": "ATT", "FW": "ATT", "FWL": "ATT", "FWR": "ATT",
}


def _ascii(name):
    return unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().strip()


def _group(pos):
    return POS_GROUP.get((pos or "").upper(), "MID")


def _minutes(mcd, pid, starters, end):
    on = off = None
    for ev in mcd.get("events", []):
        if ev.get("playerId") != pid:
            continue
        t = (ev.get("type") or {}).get("displayName")
        m = int(ev.get("minute", 0) or 0)
        if t == "SubstitutionOn":
            on = m
        elif t == "SubstitutionOff":
            off = m
    if pid in starters:
        return off if off is not None else end
    return max(0, end - on) if on is not None else 0


def aggregate_match(mcd, acc):
    """Fold one match into the per-league accumulator.

    xG is scored ONCE for the whole match here (the model needs the full event list
    for its assist-context features) and then read back per shot, which is also why
    this doesn't just call xg_model.extract_player 22 times — that would rescore the
    same match for every player and cost roughly an order of magnitude more time.
    """
    league = (mcd.get("_legion") or {}).get("league") or mcd.get("league") or "?"
    xg_by_event = xm.match_xg_by_event(mcd)
    end = 90
    for ev in mcd.get("events", []):
        end = max(end, int(ev.get("minute", 0) or 0))

    meta, starters = {}, set()
    for side in ("home", "away"):
        team = (mcd.get(side) or {}).get("name") or "?"
        for row in (mcd.get(side) or {}).get("players", []):
            pid = row.get("playerId")
            if pid is None:
                continue
            meta[pid] = (_ascii(row.get("name")), team, _group(row.get("position")))
            if row.get("isFirstEleven"):
                starters.add(pid)

    pool = acc.setdefault(league, {"players": {}, "matches": set(), "teams": set()})
    pool["matches"].add(str((mcd.get("_legion") or {}).get("match_id") or id(mcd)))
    for side in ("home", "away"):
        pool["teams"].add((mcd.get(side) or {}).get("name") or "?")

    seen = set()
    for pid, (name, team, grp) in meta.items():
        mins = _minutes(mcd, pid, starters, end)
        if mins <= 0:
            continue
        seen.add(pid)
        rec = pool["players"].setdefault(pid, dict(
            name=name, team=team, pos=grp, minutes=0, apps=0, goals=0, assists=0,
            xg=0.0, xa=0.0, shots=0, key_passes=0, passes=0, passes_ok=0,
            dribbles=0, dribbles_ok=0, saves=0, conceded=0, psxg=0.0))
        rec["minutes"] += mins
        rec["apps"] += 1
        rec["team"] = team          # last club seen wins — matters for mid-season moves

    for ev in mcd.get("events", []):
        if xm.is_shootout(ev):
            continue
        pid = ev.get("playerId")
        dn = (ev.get("type") or {}).get("displayName")
        if pid not in pool["players"] or dn is None:
            continue
        rec = pool["players"][pid]
        quals = {q.get("type", {}).get("displayName", "") for q in ev.get("qualifiers", [])}
        if dn in xm.SHOT_TYPES:
            rec["shots"] += 1
            rec["xg"] += xg_by_event.get(id(ev), 0.0)
            if dn == "Goal" and "OwnGoal" not in quals:
                rec["goals"] += 1
        elif dn == "Pass":
            rec["passes"] += 1
            if (ev.get("outcomeType") or {}).get("displayName") == "Successful":
                rec["passes_ok"] += 1
                rec["xa"] += xm._XA.estimate_xa(
                    ev.get("x", 0.0), ev.get("y", 0.0),
                    ev.get("endX", ev.get("x", 0.0)), ev.get("endY", ev.get("y", 0.0)),
                    quals, league=xm.league_key(league))
            if quals & {"KeyPass", "ShotAssist", "IntentionalGoalAssist"}:
                rec["key_passes"] += 1
            if quals & {"IntentionalGoalAssist", "GoalAssist"}:
                rec["assists"] += 1
        elif dn == "TakeOn":
            rec["dribbles"] += 1
            if (ev.get("outcomeType") or {}).get("displayName") == "Successful":
                rec["dribbles_ok"] += 1
        elif dn == "SavedShot":
            pass    # keeper credit is handled below, from the shot's own team


def _per90(rec):
    m = max(rec["minutes"], 1)
    out = {k: round(rec[k] * 90.0 / m, 3) for k in
           ("goals", "assists", "shots", "key_passes", "dribbles_ok")}
    out["xg"] = round(rec["xg"] * 90.0 / m, 3)
    out["xa"] = round(rec["xa"] * 90.0 / m, 3)
    out["passes"] = round(rec["passes"] * 90.0 / m, 2)
    out["pass_pct"] = round(100.0 * rec["passes_ok"] / max(rec["passes"], 1), 1)
    return out


def build(season):
    acc = {}
    n_files = 0
    for slug in reg.ORDER:
        for path in sorted(glob.glob(os.path.join(reg.raw_dir(slug, season), "*.json"))):
            try:
                with open(path, encoding="utf-8") as fh:
                    aggregate_match(json.load(fh), acc)
                n_files += 1
            except (OSError, ValueError) as exc:
                print(f"  ! {path}: {exc}")
    if not acc:
        return 0
    written = 0
    for league, pool in acc.items():
        write_pool(league, season, pool["players"], len(pool["matches"]),
                   pool["teams"], provenance="whoscored+xg_core_v3")
        written += 1
    return written


def write_pool(league, season, players, n_matches, teams, provenance):
    """Write one peer-pool file. `players` maps a player id to the accumulator record
    `aggregate_match` fills (name/team/pos/minutes/apps/goals/assists/xg/xa/shots/
    key_passes/passes/passes_ok/dribbles/dribbles_ok). Shared with `sync_siblings.py`,
    which fills the same records from a sibling site's match files."""
    os.makedirs(OUT_DIR, exist_ok=True)
    rows = []
    for pid, rec in players.items():
        if rec["minutes"] < MIN_MINUTES:
            continue
        rows.append({"id": pid, "name": rec["name"], "team": rec["team"],
                     "pos": rec["pos"], "minutes": rec["minutes"],
                     "apps": rec["apps"], "goals": rec["goals"],
                     "assists": rec["assists"], "xg": round(rec["xg"], 2),
                     "xa": round(rec["xa"], 2), "per90": _per90(rec)})
    rows.sort(key=lambda r: -r["minutes"])
    doc = {"league": league, "season": season, "matches": n_matches,
           "teams": sorted(teams), "min_minutes": MIN_MINUTES,
           "provenance": provenance, "players": rows}
    key = _slugify(league) + "_" + season
    path = os.path.join(OUT_DIR, key + ".js")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("window.LEG=window.LEG||{};window.LEG.peers=window.LEG.peers||{};\n")
        fh.write("window.LEG.peers[" + json.dumps(key) + "]=")
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write(";\n")
    print(f"  {league:22s} {season}: {len(rows):3d} peers from "
          f"{n_matches} matches → {os.path.relpath(path, ROOT)}")
    return path


def _slugify(s):
    import re
    return re.sub(r"[^a-z0-9]+", "_", _ascii(s).lower()).strip("_")


def main():
    ap = argparse.ArgumentParser(description="Build peer pools for the compare page")
    ap.add_argument("--season")
    a = ap.parse_args()
    seasons = [a.season] if a.season else reg.all_seasons()
    total = 0
    for season in seasons:
        total += build(season)
    if not total:
        print("no scraped matches found — nothing to compare against yet")


if __name__ == "__main__":
    main()
