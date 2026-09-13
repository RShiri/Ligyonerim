#!/usr/bin/env python3
"""Rebuild our players' seasons from the sibling sites (XLALIGA, XEPL) — no scrape.

XLALIGA and XEPL scrape whole leagues from WhoScored and publish, per match, a derived
`<dashboard>/matches_detail/<id>.js`: every shot with its v3 xG and goal-mouth landing
spot, every pass with end point and key/assist/cross/through flags, every take-on, and
both line-ups with minutes and ratings. Next to it, `<dashboard>/players.js` carries
season aggregates keyed by WhoScored player id. Together that is everything
`build_player_data.assemble()` needs — so when one of ours plays in La Liga or the
Premier League, his season can be rebuilt from the sibling repo alone, on any machine,
with no browser and without reaching WhoScored. The GitHub Actions workflow in
`.github/workflows/sync-siblings.yml` runs exactly this once a day.

    py legion/sync_siblings.py --fetch                 # sparse-clone/update, then sync
    py legion/sync_siblings.py                         # use what is under legion/siblings/
    py legion/sync_siblings.py --siblings-dir ~/src    # dev checkouts (xlaliga/, xepl/)
    py legion/sync_siblings.py --player solomon --no-peers

What it deliberately does NOT do:

* It never guesses who a player is. A player is found in a sibling by the WhoScored
  id in the registry, or — only while that id is unknown — by one of the exact
  spellings under `aliases` in `players.py`, whole-string after accent folding. A
  player found by alias gets his id written back to `players_ids.json`.
* It never touches a season no sibling covers. Those keep whatever file they have.
* It never rescores xG. The sibling already ran the same `xg_core_v3` model over the
  full event stream (with the assist-context features a derived file cannot carry),
  so its per-shot xG is taken as-is. xA is different: the site sizes each chance-
  creation arrow by its own pass's xA, and the sibling only publishes each player's
  per-match total. So every pass is scored with the vendored `xg_core` xA model using
  the qualifiers the sibling kept (cross / through-ball / key pass / assist), and the
  per-match set is then scaled so it sums to the sibling's own per-match figure —
  the totals on this site match the sibling's, the split between passes is the
  model's best estimate from geometry.

Coverage is whatever the siblings have scraped: as of the first run, Solomon at
Fulham 2022/23, Tottenham 2023/24 (XEPL) and Villarreal 2025/26 (XLALIGA). When XEPL
scrapes 2026/27, Khalaili's Crystal Palace season appears here on the next run.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from legion import players as reg
from legion import xg_model as xm
from legion import build_player_data as bpd
from legion import build_compare as bc

# One entry per sibling repository. `dashboard` is the folder that holds
# matches_detail/ and players.js; `league`/`country` label the matches, because the
# match files themselves are not reliable there (XLALIGA's still say "Group Stage",
# inherited from the World Cup port).
SIBLINGS = {
    "XLALIGA": dict(repo="https://github.com/RShiri/XLALIGA.git", branch="main",
                    dashboard="laliga_dashboard", league="La Liga", country="ESP"),
    "XEPL": dict(repo="https://github.com/RShiri/XEPL.git", branch="main",
                 dashboard="epl_dashboard", league="Premier League", country="ENG"),
}

DEFAULT_DIR = os.path.join(HERE, "siblings")      # git-ignored
IDS_FILE = reg.IDS_FILE

BODY = {"Right Foot": "right", "Left Foot": "left", "Header": "head"}
SIT = {"Penalty": "penalty", "Free Kick": "freekick", "Corner": "corner",
       "Set Piece": "setpiece", "Fast Break": "counter"}

_HDR_RE = {
    "home": re.compile(r'"home"\s*:\s*\{\s*"name"\s*:\s*"((?:[^"\\]|\\.)*)"'),
    "away": re.compile(r'"away"\s*:\s*\{\s*"name"\s*:\s*"((?:[^"\\]|\\.)*)"'),
    "date": re.compile(r'"date"\s*:\s*"(\d{4}-\d{2}-\d{2})'),
}


# ----------------------------------------------------------------------------- git

def _git(args, cwd=None, check=True):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
    return r.stdout.strip()


def fetch(name, cfg, base):
    """Sparse, shallow, blob-less clone of just the two paths we read; a plain
    fetch+reset on later runs. ~300 MB of match files per sibling, nothing else."""
    dst = os.path.join(base, name.lower())
    paths = [f"/{cfg['dashboard']}/players.js", f"/{cfg['dashboard']}/matches_detail/"]
    if not os.path.isdir(os.path.join(dst, ".git")):
        os.makedirs(base, exist_ok=True)
        print(f"  cloning {cfg['repo']} ({cfg['branch']}) → {os.path.relpath(dst, ROOT)}")
        _git(["clone", "--depth", "1", "--filter=blob:none", "--no-checkout",
              "--branch", cfg["branch"], cfg["repo"], dst])
        _git(["sparse-checkout", "set", "--no-cone"] + paths, cwd=dst)
        _git(["checkout", cfg["branch"]], cwd=dst)
    else:
        print(f"  updating {os.path.relpath(dst, ROOT)}")
        _git(["sparse-checkout", "set", "--no-cone"] + paths, cwd=dst)
        _git(["fetch", "--depth", "1", "origin", cfg["branch"]], cwd=dst)
        _git(["reset", "--hard", "FETCH_HEAD"], cwd=dst)
    return dst


def describe(path):
    """Commit + date of a sibling checkout, for the provenance stamp."""
    try:
        sha = _git(["rev-parse", "--short", "HEAD"], cwd=path)
        when = _git(["log", "-1", "--format=%cs"], cwd=path)
        return sha, when
    except RuntimeError:
        return None, None


# ------------------------------------------------------------------------- reading

def _read_js_object(path):
    txt = open(path, encoding="utf-8").read()
    m = re.search(r"=\s*(\{.*\})\s*;?\s*$", txt, re.S)
    return json.loads(m.group(1)) if m else None


def _fold(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def season_of(date):
    """'2024-08-16' → '2024-25' (a season starts in July). Same rule as the siblings."""
    y, m = int(date[:4]), int(date[5:7])
    start = y if m >= 7 else y - 1
    return f"{start}-{str(start + 1)[2:]}"


def _header(path):
    """(home, away, date) from the first kilobyte of a match file — enough to decide
    whether it is worth parsing the whole 200 KB."""
    with open(path, encoding="utf-8") as fh:
        head = fh.read(1500)
    got = {}
    for k, rx in _HDR_RE.items():
        m = rx.search(head)
        got[k] = m.group(1) if m else None
    return got


def match_files(sibling_dir, cfg):
    d = os.path.join(sibling_dir, cfg["dashboard"], "matches_detail")
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, f) for f in os.listdir(d)
                  if f.endswith(".js") and not f.startswith("_"))


def index_matches(files):
    """season → team → [paths]. One header read per file, no full parse."""
    idx = collections.defaultdict(lambda: collections.defaultdict(list))
    for f in files:
        h = _header(f)
        if not (h["home"] and h["away"] and h["date"]):
            continue
        s = season_of(h["date"])
        idx[s][h["home"]].append(f)
        idx[s][h["away"]].append(f)
    return idx


# ------------------------------------------------------------------ who is ours?

def find_ours(players_js, registry):
    """(slug, season) → [(pid, name-as-spelled, team), ...] for every one of ours a
    sibling lists. Id first; alias only while the id is unknown."""
    found = collections.defaultdict(list)
    resolved = {}
    for season, rows in (players_js or {}).items():
        for slug in reg.ORDER:
            p = registry[slug]
            pid = p["ids"].get("whoscored")
            aliases = {_fold(a) for a in p.get("aliases", [])}
            for r in rows:
                hit = (r.get("pid") == pid) if pid else (_fold(r.get("name")) in aliases)
                if not hit:
                    continue
                found[(slug, season)].append((r.get("pid"), r.get("name"), r.get("team")))
                if not pid and r.get("pid"):
                    resolved[slug] = r["pid"]
    return found, resolved


def write_back_ids(resolved):
    """Persist ids learned by alias into players_ids.json, the same file fotmob.py
    --resolve writes, so from now on the id identifies the player."""
    if not resolved:
        return
    doc = {"ids": {}, "teams": {}}
    if os.path.exists(IDS_FILE):
        try:
            doc = json.load(open(IDS_FILE, encoding="utf-8"))
        except (OSError, ValueError):
            pass
    doc.setdefault("ids", {})
    for slug, pid in resolved.items():
        doc["ids"].setdefault(slug, {})["whoscored"] = pid
        print(f"  resolved WhoScored id for {slug}: {pid} → {os.path.relpath(IDS_FILE, ROOT)}")
    with open(IDS_FILE, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


# ------------------------------------------------------------ per-match extraction

def _lineup_entry(d, side, name):
    lu = (d.get("lineups") or {}).get(side) or {}
    for grp in ("starters", "subs"):
        for p in lu.get(grp, []):
            if p.get("name") == name:
                return p, grp == "starters"
    return None, False


def extract_from_detail(d, name, side, role, league):
    """The sibling's per-match file → the same dict `xg_model.extract_player` returns
    for a raw scrape, for ONE player. Coordinates are already WhoScored 0-100
    attacking left→right in these files, as the site expects."""
    lg = xm.league_key(league)
    shots, passes, dribbles, gk = [], [], [], []
    tally = dict(goals=0, assists=0, shots=0, on_target=0, xg=0.0, xa=0.0,
                 passes=0, passes_ok=0, key_passes=0, dribbles=0, dribbles_ok=0,
                 saves=0, conceded=0, psxg=0.0, high_claims=0, sweeps=0)

    for s in d.get("shots", []):
        xg = float(s.get("xg") or 0.0)
        goal = bool(s.get("goal"))
        on_t = bool(s.get("onTarget"))          # the sibling already excludes blocks
        gy, gz = s.get("gy"), s.get("gz")
        minute = int(s.get("min") or 0)
        if s.get("player") == name and s.get("team") == side:
            shots.append(dict(x=float(s["x"]), y=float(s["y"]), gy=gy, gz=gz, xg=xg,
                              goal=goal, on_target=on_t, minute=minute,
                              body=BODY.get(s.get("body"), "other"),
                              situation=SIT.get(s.get("sit"), "open"),
                              big=bool(s.get("big"))))
            tally["shots"] += 1
            tally["xg"] += xg
            tally["goals"] += 1 if goal else 0
            tally["on_target"] += 1 if on_t else 0
        elif role == "GK" and s.get("team") != side:
            ps = xm.psxg(xg, gy, gz, on_t or goal)
            gk.append(dict(x=float(s["x"]), y=float(s["y"]), gy=gy, gz=gz, xg=xg,
                           psxg=ps, goal=goal, on_target=on_t or goal, minute=minute,
                           body=BODY.get(s.get("body"), "other"),
                           situation=SIT.get(s.get("sit"), "open")))
            if goal:
                tally["conceded"] += 1
            elif on_t:
                tally["saves"] += 1
            tally["psxg"] += ps

    for pa in d.get("passes", []):
        if pa.get("player") != name or pa.get("team") != side:
            continue
        x, y = float(pa.get("x") or 0.0), float(pa.get("y") or 0.0)
        ex = float(pa.get("ex") if pa.get("ex") is not None else x)
        ey = float(pa.get("ey") if pa.get("ey") is not None else y)
        ok = bool(pa.get("ok"))
        quals = set()
        if pa.get("key"):
            quals.add("KeyPass")
        if pa.get("assist"):
            quals.add("IntentionalGoalAssist")
        if pa.get("cross"):
            quals.add("Cross")
        if pa.get("through"):
            quals.add("Throughball")
        flags = xm.pass_flags(None, x, y, ex, ey, quals)
        xa = xm._XA.estimate_xa(x, y, ex, ey, quals, league=lg) if ok else 0.0
        passes.append(dict(x=x, y=y, ex=ex, ey=ey, ok=ok, flags=flags,
                           minute=int(pa.get("min") or 0), xa=xa))
        tally["passes"] += 1
        tally["passes_ok"] += 1 if ok else 0
        if flags & xm.F_KEY:
            tally["key_passes"] += 1
        if flags & xm.F_ASSIST:
            tally["assists"] += 1

    for dr in d.get("dribbles", []):
        if dr.get("player") != name or dr.get("team") != side:
            continue
        dribbles.append(dict(x=float(dr.get("x") or 0.0), y=float(dr.get("y") or 0.0),
                             ok=bool(dr.get("ok")), minute=int(dr.get("min") or 0)))
        tally["dribbles"] += 1
        tally["dribbles_ok"] += 1 if dr.get("ok") else 0

    # Scale per-pass xA to the sibling's own per-match figure for this player (its
    # model saw every qualifier; ours saw four). Totals then agree across the sites.
    entry, _ = _lineup_entry(d, side, name)
    target = float((entry or {}).get("xa") or 0.0)
    est = sum(a["xa"] for a in passes)
    if est > 0:
        k = target / est
        for a in passes:
            a["xa"] = round(a["xa"] * k, 5)
    tally["xa"] = round(sum(a["xa"] for a in passes), 3)
    tally["xg"] = round(tally["xg"], 3)
    tally["psxg"] = round(tally["psxg"], 3)
    return dict(shots=shots, passes=passes, dribbles=dribbles, gk=gk, tally=tally)


def match_row(d, name, team, role, league):
    """One `assemble()` row for a match the player actually took part in, else None."""
    if (d.get("home") or {}).get("name") == team:
        side = "home"
    elif (d.get("away") or {}).get("name") == team:
        side = "away"
    else:
        return None
    entry, _ = _lineup_entry(d, side, name)
    if entry is None:
        return None                               # not in the squad that day
    mins = int(entry.get("mins") or 0)
    if mins <= 0:
        return None                               # unused substitute
    home, away = d["home"]["name"], d["away"]["name"]
    hs, as_ = d["home"].get("score"), d["away"].get("score")
    score = f"{hs} : {as_}" if hs is not None and as_ is not None else ""
    hdr = dict(date=d.get("date") or "", home=home, away=away, score=score,
               club=home if side == "home" else away,
               opp=away if side == "home" else home, is_home=side == "home")
    return dict(id=str(d.get("id") or ""), sort=(hdr["date"], str(d.get("id") or "")),
                hdr=hdr, comp=league, mins=mins, rating=entry.get("rating"),
                ex=extract_from_detail(d, name, side, role, league))


# ------------------------------------------------------------------- peer pools

def _pos_group(counter):
    """Most common non-'Sub' line-up position, mapped to the compare page's groups."""
    for pos, _ in counter.most_common():
        if pos != "Sub":
            return bc._group(pos)
    return "MID"


def aggregate_pool(files, name_to_pid):
    """Every player in every match of one league-season → build_compare records."""
    players, teams = {}, set()
    positions = collections.defaultdict(collections.Counter)
    key_of = {}

    def rec_for(name, team):
        k = key_of.get((name, team))
        if k is None:
            k = name_to_pid.get((name, team)) or name_to_pid.get(name) or f"n:{_fold(name)}"
            key_of[(name, team)] = k
        r = players.get(k)
        if r is None:
            r = players[k] = dict(
                name=name, team=team, pos="MID", minutes=0, apps=0, goals=0, assists=0,
                xg=0.0, xa=0.0, shots=0, key_passes=0, passes=0, passes_ok=0,
                dribbles=0, dribbles_ok=0, saves=0, conceded=0, psxg=0.0)
        r["team"] = team                          # last club seen wins, like the raw path
        return r

    for f in files:
        d = _read_js_object(f)
        if not d:
            continue
        tn = {"home": d["home"]["name"], "away": d["away"]["name"]}
        teams.update(tn.values())
        for side in ("home", "away"):
            lu = (d.get("lineups") or {}).get(side) or {}
            for grp in ("starters", "subs"):
                for p in lu.get(grp, []):
                    mins = int(p.get("mins") or 0)
                    if mins <= 0:
                        continue
                    r = rec_for(p["name"], tn[side])
                    r["minutes"] += mins
                    r["apps"] += 1
                    r["goals"] += int(p.get("g") or 0)
                    r["assists"] += int(p.get("a") or 0)
                    r["xg"] += float(p.get("xg") or 0.0)
                    r["xa"] += float(p.get("xa") or 0.0)
                    positions[id(r)][p.get("pos") or "Sub"] += 1
        for s in d.get("shots", []):
            if s.get("team") in tn and s.get("player"):
                rec_for(s["player"], tn[s["team"]])["shots"] += 1
        for pa in d.get("passes", []):
            if pa.get("team") not in tn or not pa.get("player"):
                continue
            r = rec_for(pa["player"], tn[pa["team"]])
            r["passes"] += 1
            if pa.get("ok"):
                r["passes_ok"] += 1
            if pa.get("key") or pa.get("assist"):
                r["key_passes"] += 1
        for dr in d.get("dribbles", []):
            if dr.get("team") in tn and dr.get("player"):
                r = rec_for(dr["player"], tn[dr["team"]])
                r["dribbles"] += 1
                if dr.get("ok"):
                    r["dribbles_ok"] += 1

    for r in players.values():
        r["pos"] = _pos_group(positions[id(r)])
    return players, teams


# ------------------------------------------------------------------------- main

def sync(base, only_player=None, only_season=None, peers=True):
    registry = reg.load_resolved_ids()
    built, resolved_all = [], {}

    for name, cfg in SIBLINGS.items():
        sdir = os.path.join(base, name.lower())
        pjs = os.path.join(sdir, cfg["dashboard"], "players.js")
        if not os.path.exists(pjs):
            print(f"{name}: no checkout at {os.path.relpath(sdir, ROOT)} (run with --fetch)")
            continue
        sha, when = describe(sdir)
        players_js = _read_js_object(pjs) or {}
        found, resolved = find_ours(players_js, registry)
        resolved_all.update(resolved)
        if not found:
            print(f"{name}: none of ours in {len(players_js)} seasons")
            continue

        files = match_files(sdir, cfg)
        by_season = index_matches(files)
        print(f"{name} @ {sha} ({when}): {len(files)} match files, "
              f"{len(found)} of our player-seasons")

        # name+team → pid, and bare name → pid when unambiguous, for the peer pools
        name_to_pid = {}
        for season, rows in players_js.items():
            for r in rows:
                if r.get("pid") and r.get("name"):
                    name_to_pid[(r["name"], r.get("team"))] = r["pid"]
                    name_to_pid.setdefault(r["name"], r["pid"])
        for season, rows in players_js.items():
            seen = collections.Counter(r["name"] for r in rows if r.get("name"))
            for n, c in seen.items():
                if c > 1 and n in name_to_pid:
                    name_to_pid.pop(n, None)   # two players, one spelling: keep (name, team) only

        pool_seasons = set()
        for (slug, season), hits in sorted(found.items()):
            if only_player and slug != only_player:
                continue
            if only_season and season != only_season:
                continue
            p = registry[slug]
            rows = []
            clubs = []
            for pid, spelled, team in hits:
                clubs.append(team)
                for f in by_season.get(season, {}).get(team, []):
                    d = _read_js_object(f)
                    if not d:
                        continue
                    row = match_row(d, spelled, team, p["role"], cfg["league"])
                    if row:
                        rows.append(row)
            if not rows:
                print(f"  {p['name_en']:16s} {season}: listed at {', '.join(clubs)} "
                      f"but no match files carry him — skipped")
                continue

            spells = _spells_for(p, season, clubs, cfg)
            # Only stable facts go on the document. The sibling's commit is printed in
            # the run log instead: stamping it here would change every synced file on
            # every sibling push, and the daily job would commit pure churn.
            source = {"sibling": name, "repo": cfg["repo"]}
            doc = bpd.assemble(p, season, rows,
                               provenance=f"{name}:whoscored+xg_core_v3",
                               spells=spells, source=source)
            path = bpd.write(slug, season, doc)
            t = doc["totals"]
            sib = [r for r in players_js.get(season, []) if r.get("pid") == hits[0][0]]
            sib_line = ""
            if sib:
                s0 = sib[0]
                sib_line = (f"   [sibling: {s0.get('mp')} apps, {s0.get('mins')} min, "
                            f"{s0.get('g')}g {s0.get('a')}a, xG {s0.get('xg')}, xA {s0.get('xa')}]")
            print(f"  {p['name_en']:16s} {season}: {t['apps']:2d} matches, {t['minutes']:4d} min, "
                  f"{t['goals']}g {t['assists']}a, xG {t['xg']}, xA {t['xa']} → {path}{sib_line}")
            built.append((slug, season))
            pool_seasons.add(season)

        # One peer pool per league-season one of ours played in: every player in every
        # match of that season, so the compare page has the whole league to rank against.
        for season in sorted(pool_seasons) if peers else []:
            season_files = sorted({f for fs in by_season.get(season, {}).values() for f in fs})
            if not season_files:
                continue
            players, teams = aggregate_pool(season_files, name_to_pid)
            bc.write_pool(cfg["league"], season, players, len(season_files), teams,
                          provenance=f"{name}:whoscored+xg_core_v3")

    write_back_ids(resolved_all)
    return built


def _spells_for(p, season, clubs, cfg):
    """The registry's timeline for the season, plus a spell synthesised from the
    sibling when it shows a club the registry does not list. The registry wins on
    anything it does say; the synthesised spell is flagged in its note."""
    spells = [dict(sp) for sp in reg.spells_in(p["slug"], season)]
    have = {(sp["club"], sp["league"]) for sp in spells}
    for club in clubs:
        if (club, cfg["league"]) in have:
            continue
        if any(sp["league"] == cfg["league"] for sp in spells):
            continue                              # same league, different spelling of the club
        spells.append({"season": season, "club": club, "league": cfg["league"],
                       "country": cfg["country"], "from": None, "to": None,
                       "note": "זוהה אוטומטית מהאתר האחות"})
        print(f"  ! registry has no {cfg['league']} spell for {p['slug']} in {season}; "
              f"added '{club}' from the sibling — please confirm it in players.py")
    return spells


def main():
    ap = argparse.ArgumentParser(description="Sync our players' seasons from XLALIGA / XEPL")
    ap.add_argument("--fetch", action="store_true", help="clone/update the sibling checkouts first")
    ap.add_argument("--siblings-dir", default=os.environ.get("LEGION_SIBLINGS_DIR") or DEFAULT_DIR,
                    help="where the sibling checkouts live (<dir>/xlaliga, <dir>/xepl)")
    ap.add_argument("--player")
    ap.add_argument("--season")
    ap.add_argument("--no-peers", action="store_true", help="skip the compare-page peer pools")
    a = ap.parse_args()

    base = os.path.abspath(a.siblings_dir)
    if a.fetch:
        print("fetching siblings")
        for name, cfg in SIBLINGS.items():
            fetch(name, cfg, base)
    built = sync(base, only_player=a.player, only_season=a.season, peers=not a.no_peers)
    if built:
        print(f"synced {len(built)} player-season(s); now run legion/build_index.py")
    else:
        print("nothing synced")


if __name__ == "__main__":
    main()
