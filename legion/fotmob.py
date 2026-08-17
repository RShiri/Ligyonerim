#!/usr/bin/env python3
"""Token-free FotMob layer: resolve player ids, pull career + per-season totals.

This is the cheap half of the pipeline — no browser, no Chrome, just HTTP. It gives
the site something real to show for every season (club, competition, appearances,
minutes, goals, assists, rating) long before the heavy WhoScored event scrape has
run, which is what makes the season switcher useful on day one.

Two entry points:

    py legion/fotmob.py --resolve            # search each tracked player, cache ids
    py legion/fotmob.py --profile --all      # career + season totals -> profiles/

FotMob's public `api.fotmob.com` edge is Varnish/JA3-gated: plain `requests` gets a
403 while a browser-TLS client sails through. We use curl_cffi when it's installed
(the same trick XLALIGA's scraper uses) and fall back to urllib, which still works
from residential IPs. Nothing here needs the signed `x-mas` header — that gate only
covers the richer `www.fotmob.com/api/*` match endpoints.

Output shape (`legion/profiles/<slug>.json`) is deliberately source-shaped, not
site-shaped: raw-ish rows keyed by season and tournament. `build_player_data.py`
is the only thing that decides what the site sees.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from legion import players as reg

PROFILE_DIR = os.path.join(HERE, "profiles")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")


def http_json(url, timeout=25, retries=3):
    """GET JSON through a browser-like client. Returns None on a hard failure —
    every caller degrades rather than crashing a whole run over one player."""
    last = None
    for attempt in range(retries):
        try:
            try:
                from curl_cffi import requests as creq
                r = creq.get(url, headers={"User-Agent": UA}, timeout=timeout,
                             impersonate="chrome")
                if r.status_code == 200:
                    return r.json()
                last = f"HTTP {r.status_code}"
            except ImportError:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=timeout) as fh:
                    return json.loads(fh.read().decode("utf-8", "replace"))
        except Exception as exc:                     # network, TLS, JSON, all of it
            last = repr(exc)
        time.sleep(1.5 * (attempt + 1))
    print(f"  ! fetch failed: {url}  ({last})")
    return None


def search_player(term):
    """FotMob search → [(id, name, club)] best-first."""
    url = ("https://api.fotmob.com/api/searchapi/?hits=10&lang=en&term="
           + urllib.parse.quote(term))
    j = http_json(url) or {}
    out = []
    # the endpoint has changed shape more than once; accept both known layouts
    buckets = []
    if isinstance(j.get("squad"), dict):
        buckets = j["squad"].get("dataset") or []
    elif isinstance(j.get("players"), list):
        buckets = j["players"]
    for row in buckets:
        pid = row.get("id") or row.get("participantId")
        if pid:
            out.append((int(pid), row.get("name") or row.get("participantName"),
                        row.get("teamName") or row.get("teamname")))
    return out


def player_data(pid):
    return http_json(f"https://api.fotmob.com/api/playerData?id={pid}")


def _season_rows(pd):
    """Flatten FotMob's career/statSeasons block into rows we can key by season.

    FotMob has shipped at least three shapes for this; rather than pin one, we walk
    whatever nested lists exist and keep any dict that carries a season-looking key
    plus a numeric stat. Anything we can't read is skipped, not guessed.
    """
    rows = []

    def walk(node, ctx):
        if isinstance(node, list):
            for n in node:
                walk(n, ctx)
            return
        if not isinstance(node, dict):
            return
        ctx = dict(ctx)
        for key in ("name", "tournamentName", "leagueName"):
            if isinstance(node.get(key), str) and node.get(key):
                ctx["tournament"] = node[key]
                break
        if isinstance(node.get("teamName"), str):
            ctx["club"] = node["teamName"]
        season = node.get("season") or node.get("seasonName") or node.get("startSeason")
        stats = node.get("stats") or node.get("statsArr") or node.get("statistics")
        if season and stats:
            rows.append({"season": _norm_season(str(season)),
                         "tournament": ctx.get("tournament"),
                         "club": ctx.get("club"),
                         "stats": _flat_stats(stats)})
        for v in node.values():
            if isinstance(v, (list, dict)):
                walk(v, ctx)

    walk(pd, {})
    return rows


def _flat_stats(stats):
    """FotMob stats come as [["Goals", {"value": 6}], ...] or as a flat dict."""
    out = {}
    if isinstance(stats, dict):
        for k, v in stats.items():
            if isinstance(v, (int, float)):
                out[_stat_key(k)] = v
            elif isinstance(v, dict) and isinstance(v.get("value"), (int, float)):
                out[_stat_key(k)] = v["value"]
        return out
    if isinstance(stats, list):
        for row in stats:
            if isinstance(row, list) and len(row) >= 2:
                label, val = row[0], row[1]
                if isinstance(val, dict):
                    val = val.get("value")
                if isinstance(label, str) and isinstance(val, (int, float)):
                    out[_stat_key(label)] = val
            elif isinstance(row, dict):
                out.update(_flat_stats(row))
    return out


_STAT_ALIASES = {
    "goals": "goals", "assists": "assists", "matches": "apps",
    "matches started": "starts", "started": "starts", "appearances": "apps",
    "minutes played": "minutes", "minutes": "minutes",
    "fotmob rating": "rating", "rating": "rating",
    "expected goals (xg)": "xg", "expected goals": "xg", "xg": "xg",
    "expected assists (xa)": "xa", "expected assists": "xa", "xa": "xa",
    "shots": "shots", "shots on target": "sot", "chances created": "key_passes",
    "clean sheets": "clean_sheets", "saves": "saves",
    "goals conceded": "conceded", "save percentage": "save_pct",
}


def _stat_key(label):
    return _STAT_ALIASES.get(str(label).strip().lower(), str(label).strip().lower())


def _norm_season(s):
    """"2025/2026" / "2025/26" / "2025" → "2025-26"."""
    s = s.replace("–", "-").replace("/", "-").strip()
    parts = [p for p in s.split("-") if p.strip().isdigit()]
    if len(parts) == 2:
        return f"{parts[0][:4]}-{parts[1][-2:]}"
    if len(parts) == 1 and len(parts[0]) == 4:
        return f"{parts[0]}-{str(int(parts[0]) + 1)[-2:]}"
    return s


def resolve_ids():
    """Search FotMob for each tracked player, write legion/players_ids.json."""
    out = {"ids": {}}
    for slug in reg.ORDER:
        p = reg.PLAYERS[slug]
        known = p["ids"].get("fotmob")
        if known:
            print(f"{p['name_en']:18s} fotmob={known} (already known)")
            out["ids"][slug] = {"fotmob": known}
            continue
        hits = search_player(p["name_en"])
        if not hits:
            print(f"{p['name_en']:18s} NOT FOUND")
            continue
        pid, name, club = hits[0]
        print(f"{p['name_en']:18s} fotmob={pid}  ({name} — {club})")
        out["ids"][slug] = {"fotmob": pid}
    path = os.path.join(HERE, "players_ids.json")
    prev = {}
    if os.path.exists(path):
        try:
            prev = json.load(open(path, encoding="utf-8"))
        except ValueError:
            prev = {}
    prev.setdefault("ids", {}).update(out["ids"])
    json.dump(prev, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"→ {path}")


def build_profile(slug):
    p = reg.load_resolved_ids()[slug]
    pid = p["ids"].get("fotmob")
    if not pid:
        print(f"{p['name_en']}: no FotMob id — run --resolve first")
        return None
    pd = player_data(pid)
    if not pd:
        return None
    rows = _season_rows(pd)
    os.makedirs(PROFILE_DIR, exist_ok=True)
    doc = {"slug": slug, "fotmob_id": pid, "fetched": time.strftime("%Y-%m-%d"),
           "name": (pd.get("name") or p["name_en"]),
           "primary_position": ((pd.get("positionDescription") or {})
                                .get("primaryPosition") or {}).get("label"),
           "seasons": rows}
    path = os.path.join(PROFILE_DIR, f"{slug}.json")
    json.dump(doc, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{p['name_en']:18s} {len(rows):3d} season rows → {path}")
    return doc


def main():
    ap = argparse.ArgumentParser(description="FotMob layer for the legionnaires site")
    ap.add_argument("--resolve", action="store_true", help="resolve missing player ids")
    ap.add_argument("--profile", action="store_true", help="fetch career/season totals")
    ap.add_argument("--player", help="one slug (default: all)")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.resolve:
        resolve_ids()
    if a.profile or a.all:
        for slug in ([a.player] if a.player else reg.ORDER):
            build_profile(slug)
    if not (a.resolve or a.profile or a.all):
        ap.print_help()


if __name__ == "__main__":
    main()
