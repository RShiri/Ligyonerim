#!/usr/bin/env python3
"""Write site/data/_index.js — the small file every page loads first.

It answers three questions without pulling a single season file: who do we track,
which seasons actually have data, and what is the headline line for each of them.
The hub page renders entirely from this; a season file is only fetched once you
open a specific player-season.

It also carries the honesty flag: `provenance` per player-season, and a top-level
`demo` boolean that the site turns into the red banner.

    py legion/build_index.py
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from legion import players as reg

DATA = os.path.join(ROOT, "site", "data")


def _read_season_file(path):
    """Parse a generated season file back into a dict (they are `window...= {...};`)."""
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"\]\s*=\s*(\{.*\})\s*;\s*$", txt, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def _read_index(path):
    if not os.path.exists(path):
        return None
    m = re.search(r"index\s*=\s*(\{.*\})\s*;\s*$", open(path, encoding="utf-8").read(), re.S)
    try:
        return json.loads(m.group(1)) if m else None
    except ValueError:
        return None


def main():
    players, any_demo, any_real = [], False, False
    for slug in reg.ORDER:
        p = reg.PLAYERS[slug]
        seasons = []
        for path in sorted(glob.glob(os.path.join(DATA, slug, "*.js")), reverse=True):
            doc = _read_season_file(path)
            if not doc:
                continue
            t = doc.get("totals") or {}
            prov = doc.get("provenance", "unknown")
            any_demo = any_demo or prov.startswith("demo")
            any_real = any_real or not prov.startswith("demo")
            row = {
                "season": doc["season"], "provenance": prov,
                "clubs": [s["club"] for s in doc.get("spells", [])],
                "leagues": sorted({s["league"] for s in doc.get("spells", [])}),
                "apps": t.get("apps", 0), "minutes": t.get("minutes", 0),
                "goals": t.get("goals", 0), "assists": t.get("assists", 0),
                "xg": t.get("xg", 0), "xa": t.get("xa", 0),
                "rating": t.get("rating"),
                "matches": len(doc.get("matches", [])),
            }
            if doc.get("source"):
                row["source"] = doc["source"]
            if doc.get("role") == "GK" and t.get("gk"):
                row["gk"] = {k: t["gk"][k] for k in
                             ("saves", "conceded", "goals_prevented", "save_pct",
                              "clean_sheets") if k in t["gk"]}
            seasons.append(row)
        players.append({
            "slug": slug, "name_he": p["name_he"], "name_en": p["name_en"],
            "short_he": p["short_he"], "role": p["role"], "pos_he": p["pos_he"],
            "accent": p["accent"], "born": p["born"], "foot": p["foot"],
            "current": next((s["club"] for s in p["spells"]
                             if s["season"] == reg.CURRENT_SEASON), None),
            "current_league": next((s["league"] for s in p["spells"]
                                    if s["season"] == reg.CURRENT_SEASON), None),
            "timeline": [{k: sp[k] for k in ("season", "club", "league", "country", "note")}
                         for sp in p["spells"]],
            "seasons": seasons,
        })

    peers = []
    for path in sorted(glob.glob(os.path.join(DATA, "_peers", "*.js"))):
        peers.append(os.path.basename(path)[:-3])

    doc = {
        "built": time.strftime("%Y-%m-%d %H:%M"),
        "current_season": reg.CURRENT_SEASON,
        "all_seasons": reg.all_seasons(),
        "demo": any_demo,
        "mixed": any_demo and any_real,
        "players": players,
        "peers": peers,
    }
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, "_index.js")
    # Keep the old timestamp when nothing else changed, so an unattended rebuild (the
    # sibling sync runs daily) does not produce a commit whose only diff is the clock.
    prev = _read_index(path)
    if prev and {k: v for k, v in prev.items() if k != "built"} == \
            {k: v for k, v in doc.items() if k != "built"}:
        doc["built"] = prev["built"]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("window.LEG=window.LEG||{};window.LEG.index=")
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write(";\n")
    n = sum(len(p["seasons"]) for p in players)
    print(f"wrote {os.path.relpath(path, ROOT)}  "
          f"({len(players)} players, {n} player-seasons, {len(peers)} peer pools, "
          f"demo={any_demo})")


if __name__ == "__main__":
    main()
