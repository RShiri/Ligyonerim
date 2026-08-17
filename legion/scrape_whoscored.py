#!/usr/bin/env python3
"""Harvest the rich event stream for ONE player, one season at a time.

The maps are the whole point of this site, and only an event stream can draw them:
every pass with its end point, every shot with its goal-mouth landing spot, every
take-on. WhoScored's `/Matches/<id>/Live` page embeds exactly that as `matchCentreData`.

Why it is organised by CLUB and not by player: WhoScored ids are neither contiguous
nor chronological, so you cannot enumerate a player's games directly. What you *can*
do is walk the club's fixture list for the season, open each match, and keep the ones
whose line-up contains our player's id. That also naturally handles the mid-season
transfer case (Peretz 2025/26) — the season has two clubs, so we walk both fixture
lists and merge, and the builder sorts the result by date.

Resumable: a match already saved with events is skipped, so an interrupted crawl
picks up where it stopped. Expect roughly 20-40 minutes per player-season on a warm
connection; be polite, it is someone else's server.

Usage:
    py legion/scrape_whoscored.py --player gloukh --season 2025-26
    py legion/scrape_whoscored.py --player peretz --season 2025-26      # both clubs
    py legion/scrape_whoscored.py --player solomon --season 2026-27 --ids 1914240
    py legion/scrape_whoscored.py --all --season 2026-27
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from legion import players as reg

WS = "https://www.whoscored.com"
_MCD = "matchCentreData:"


def _plain_driver():
    from selenium import webdriver
    o = webdriver.ChromeOptions()
    if os.environ.get("LEGION_VISIBLE") != "1":
        o.add_argument("--headless=new")
    for a in ("--no-sandbox", "--disable-dev-shm-usage", "--window-size=1600,1000",
              "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36"):
        o.add_argument(a)
    d = webdriver.Chrome(options=o)
    d.execute_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
    return d


def make_driver():
    """Plain Selenium is the default: undetected-chromedriver is broken on recent
    Chrome (SessionNotCreatedException) and the plain path works. LEGION_USE_UC=1
    opts back in. Keep the broad `except` — the failure modes here are many and a
    crash costs a whole crawl."""
    if os.environ.get("LEGION_USE_UC") == "1":
        try:
            import undetected_chromedriver as uc
            o = uc.ChromeOptions()
            if os.environ.get("LEGION_VISIBLE") != "1":
                o.add_argument("--headless=new")
            for a in ("--no-sandbox", "--disable-dev-shm-usage", "--window-size=1600,1000"):
                o.add_argument(a)
            return uc.Chrome(options=o)
        except Exception as exc:
            print(f"  (undetected unavailable: {exc}; using plain selenium)")
    return _plain_driver()


def extract_mcd(html):
    """Pull the `matchCentreData` JSON blob out of a WhoScored match page."""
    i = html.find(_MCD)
    if i < 0:
        return None
    seg = html[i + len(_MCD):].split("matchCentreEventTypeJson")[0].strip().rstrip(",")
    try:
        return json.loads(seg)
    except ValueError:
        depth = 0
        for j, ch in enumerate(seg):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(seg[:j + 1])
                    except ValueError:
                        return None
    return None


def _key(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def find_team_id(driver, club):
    """Resolve a club name to its WhoScored team id via the site search."""
    driver.get(f"{WS}/search/?t={club.replace(' ', '+')}")
    time.sleep(2.5)
    for m in re.finditer(r'/teams/(\d+)/[^"\']*"[^>]*>([^<]+)<', driver.page_source):
        tid, name = m.group(1), m.group(2)
        if _key(name) == _key(club) or _key(club) in _key(name):
            return int(tid)
    return None


def harvest_fixture_ids(driver, team_id, season_hint=None):
    """Match ids from a club's fixtures page. WhoScored paginates by month via a
    'previous' arrow; we click back until the ids stop growing (or 14 clicks, which
    covers a full European season plus cups)."""
    driver.get(f"{WS}/teams/{team_id}/fixtures/")
    time.sleep(3.0)
    ids, stale = set(), 0
    for _ in range(14):
        found = set(re.findall(r"/matches/(\d+)/", driver.page_source, re.I))
        found |= set(re.findall(r"/Matches/(\d+)/", driver.page_source))
        before = len(ids)
        ids |= {int(x) for x in found}
        stale = stale + 1 if len(ids) == before else 0
        if stale >= 2:
            break
        try:
            from selenium.webdriver.common.by import By
            btn = driver.find_element(By.ID, "dateConfig-toggle-tglBtn-prev")
            driver.execute_script("arguments[0].click();", btn)
            time.sleep(2.2)
        except Exception:
            break
    return sorted(ids)


def scrape_match(driver, match_id, tries=3):
    for attempt in range(tries):
        try:
            driver.get(f"{WS}/matches/{match_id}/live/")
            time.sleep(3.0 + attempt)
            mcd = extract_mcd(driver.page_source)
            if mcd:
                return mcd
        except Exception as exc:
            print(f"    retry {match_id}: {exc!r}")
        time.sleep(2.0 * (attempt + 1))
    return None


def player_in(mcd, player_id, player_name=None):
    """Did our man actually play? Prefer the explicit id; fall back to an
    accent-folded name comparison only when the id has not been resolved yet."""
    for side in ("home", "away"):
        for p in (mcd.get(side) or {}).get("players", []):
            if player_id and p.get("playerId") == player_id:
                return True
            if not player_id and player_name and _key(p.get("name")) == _key(player_name):
                return True
    return False


def resolve_player_id(mcd, player_name):
    for side in ("home", "away"):
        for p in (mcd.get(side) or {}).get("players", []):
            if _key(p.get("name")) == _key(player_name):
                return p.get("playerId")
    return None


def save_match(slug, season, match_id, mcd, spell):
    out_dir = reg.raw_dir(slug, season)
    os.makedirs(out_dir, exist_ok=True)
    doc = dict(mcd)
    doc["_legion"] = {
        "match_id": match_id, "season": season, "club": spell["club"],
        "league": spell["league"], "scraped": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    doc["league"] = spell["league"]        # xg_model reads this for the calibration shift
    path = os.path.join(out_dir, f"{match_id}.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    return path


def already_have(slug, season, match_id):
    path = os.path.join(reg.raw_dir(slug, season), f"{match_id}.json")
    if not os.path.exists(path) or os.path.getsize(path) < 5000:
        return False
    try:
        with open(path, encoding="utf-8") as fh:
            return bool(json.load(fh).get("events"))
    except (OSError, ValueError):
        return False


def run(slug, season, ids=None):
    p = reg.load_resolved_ids()[slug]
    pid = p["ids"].get("whoscored")
    spells = reg.spells_in(slug, season)
    if not spells:
        print(f"{p['name_en']}: nothing tracked for {season}")
        return
    driver = make_driver()
    kept = skipped = 0
    try:
        for spell in spells:
            print(f"\n== {p['name_en']} — {spell['club']} ({spell['league']}, {season})")
            if ids:
                match_ids = ids
            else:
                tid = spell.get("whoscored_team") or find_team_id(driver, spell["club"])
                if not tid:
                    print(f"  ! could not resolve WhoScored team id for {spell['club']}")
                    continue
                print(f"  team id {tid}")
                match_ids = harvest_fixture_ids(driver, tid)
                print(f"  {len(match_ids)} candidate matches")
            for mid in match_ids:
                if already_have(slug, season, mid):
                    skipped += 1
                    continue
                mcd = scrape_match(driver, mid)
                if not mcd:
                    print(f"  - {mid}: no matchCentreData")
                    continue
                if pid is None:
                    pid = resolve_player_id(mcd, p["name_en"])
                    if pid:
                        print(f"  resolved whoscored playerId = {pid}")
                if not player_in(mcd, pid, p["name_en"]):
                    continue
                save_match(slug, season, mid, mcd, spell)
                kept += 1
                print(f"  + {mid}  ({kept} saved)")
                time.sleep(1.2)
    finally:
        try:
            driver.quit()
        except Exception:
            pass
    if pid:
        _cache_player_id(slug, pid)
    print(f"\n{p['name_en']} {season}: {kept} new, {skipped} already had")


def _cache_player_id(slug, pid):
    path = os.path.join(HERE, "players_ids.json")
    doc = {}
    if os.path.exists(path):
        try:
            doc = json.load(open(path, encoding="utf-8"))
        except ValueError:
            doc = {}
    doc.setdefault("ids", {}).setdefault(slug, {})["whoscored"] = pid
    json.dump(doc, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def main():
    ap = argparse.ArgumentParser(description="Per-player WhoScored event scrape")
    ap.add_argument("--player", help="slug: " + ", ".join(reg.ORDER))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--season", default=reg.CURRENT_SEASON)
    ap.add_argument("--ids", help="comma-separated WhoScored match ids to force")
    a = ap.parse_args()
    ids = [int(x) for x in a.ids.split(",")] if a.ids else None
    targets = reg.ORDER if a.all else ([a.player] if a.player else [])
    if not targets:
        ap.error("pass --player <slug> or --all")
    for slug in targets:
        run(slug, a.season, ids)


if __name__ == "__main__":
    main()
