#!/usr/bin/env python3
"""Per-player event extraction: shots (xG), passes (xA), take-ons, and GK actions.

xG and xA come from the vendored canonical models — `xg_core_v3` (23-feature xG,
five of whose features are read off the assisting pass, so a match is scored as a
whole and read back per shot) and `xg_core` (pass-level xA: the calibrated
probability that a completed pass turns into an assist). Both are copies of
XLALIGA's artifacts; retrain there and copy over, so all the sites agree.

What is new here is that everything is filtered to ONE player, and that the pass
extractor keeps per-pass xA rather than only the player's sum — the chance-creation
map draws one arrow per key pass sized by its own xA, which the summed API can't feed.

PSxG (post-shot xG) is derived, not trained: see `psxg()` for exactly what it does
and doesn't claim.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from xg_core.xa_score import XAScorer
from xg_core.xa_features import quals_of
from xg_core_v3 import XGScorer as XGScorerV3
from xg_core_v3.features import (SHOT_TYPES as _V3_SHOT_TYPES,
                                 is_shootout as _v3_is_shootout,
                                 _qual_set as _v3_qual_set)

_XG = XGScorerV3()
_XA = XAScorer()

SHOT_TYPES = set(_V3_SHOT_TYPES)

# Goal-mouth frame, WhoScored units: posts at GoalMouthY 45.2 / 54.8, crossbar at
# GoalMouthZ 38. Same constants the XLALIGA match centre draws with.
POST_L, POST_R, BAR = 45.2, 54.8, 38.0

# Pass flag bits — packed into one integer per pass so the shipped arrays stay small.
F_PROG   = 1 << 0   # progressive: ≥25% closer to goal, or into the box
F_FINAL3 = 1 << 1   # ends in the attacking third
F_BOX    = 1 << 2   # ends inside the penalty area
F_KEY    = 1 << 3   # led directly to a team-mate's shot
F_ASSIST = 1 << 4   # led directly to a goal
F_SET    = 1 << 5   # corner / free-kick / throw-in
F_CROSS  = 1 << 6
F_LONG   = 1 << 7   # ≥30 metres
F_SWITCH = 1 << 8   # crosses the pitch, ≥40% of the width


def league_key(league):
    """Map our league names onto the per-league calibration shifts inside the
    artifacts. Unknown leagues fall back to the artifact's global shift, which is
    the honest default — Belgium and Austria were not in the training mix."""
    return {
        "Premier League": "EPL",
        "La Liga": "LaLiga",
        "Serie A": "SerieA",
        "Bundesliga": "Bundesliga",
    }.get(league)


def is_shootout(ev):
    return _v3_is_shootout(ev)


def _type(ev):
    t = ev.get("type", {})
    return t.get("displayName") if isinstance(t, dict) else None


def _ok(ev):
    return (ev.get("outcomeType", {}) or {}).get("displayName") == "Successful"


def _quals(ev):
    return {q.get("type", {}).get("displayName", "") for q in ev.get("qualifiers", [])}


def _goal_mouth(ev):
    """(GoalMouthY, GoalMouthZ) for a shot, or (None, None) when off-frame data is
    absent — WhoScored only records them for shots that reached the goal line."""
    gy = gz = None
    for q in ev.get("qualifiers", []):
        dn = q.get("type", {}).get("displayName")
        try:
            if dn == "GoalMouthY":
                gy = round(float(q.get("value")), 1)
            elif dn == "GoalMouthZ":
                gz = round(float(q.get("value")), 1)
        except (TypeError, ValueError):
            pass
    return gy, gz


def match_xg_by_event(match_data):
    """id(event) -> calibrated xG, for every real shot in the match.

    Keyed by object identity, NOT WhoScored's eventId: eventId is not unique inside
    a match and in a meaningful share of games two *shots* share one, so an eventId
    dict silently drops shots. Callers pass back the same event objects, so id()
    is both unique and stable. Own goals and shootout kicks are excluded.
    """
    evs = match_data.get("events", [])
    byid = {e.get("eventId"): e for e in evs}
    prev_pass = None
    lg = league_key(match_data.get("league"))
    out = {}
    for ev in evs:
        dn = _type(ev)
        if dn == "Pass":
            prev_pass = ev
        if dn not in _V3_SHOT_TYPES:
            continue
        if _v3_is_shootout(ev) or "OwnGoal" in _v3_qual_set(ev):
            continue
        out[id(ev)] = _XG.xg_from_shot_event(ev, byid, prev_pass, league=lg)
    return out


def psxg(xg, gy, gz, on_target):
    """Post-shot xG: how good the shot was once it left the boot.

    NOT a trained model — it is the calibrated pre-shot xG scaled by where the ball
    crossed the goal line. Off-target shots are 0 by definition (they can never be
    saved). On-target shots are scaled by two placement factors: distance from the
    nearest post (a ball tucked inside the post is far harder to keep out than one
    at the keeper's chest) and height relative to the crossbar (the top corners are
    the hardest region). The multiplier is clamped to [0.55, 3.2] and the result to
    0.99, so a single freak placement can't manufacture a goal out of nothing.

    Use it for what it is: a like-for-like way to ask whether a keeper stopped more
    than the shots he faced were worth. For a properly trained PSxG you need shot-tracking
    data (ball trajectory + keeper position), which none of our sources publish.
    """
    if not on_target or xg is None or xg <= 0:
        return 0.0
    if gy is None:
        return round(min(xg * 1.35, 0.99), 4)          # on target, placement unknown
    half = (POST_R - POST_L) / 2.0
    centre = (POST_R + POST_L) / 2.0
    lateral = min(abs(gy - centre) / half, 1.0)        # 0 = central, 1 = on the post
    height = min(max((gz or 0.0), 0.0) / BAR, 1.0) if gz is not None else 0.25
    corner = lateral * (0.45 + 0.55 * height)          # top corners score highest
    mult = 0.85 + 2.1 * corner ** 1.4
    if height < 0.08 and lateral > 0.75:               # low and inside the post
        mult *= 1.15
    return round(min(max(xg * mult, xg * 0.55), 0.99), 4)


def _prog(x, y, ex, ey):
    """Progressive by the common definition: the pass shortens the distance to the
    opposition goal by at least 25%, or it ends inside the penalty area. Coords are
    WhoScored 0-100 attacking left-to-right, so the goal is at (100, 50)."""
    d0 = math.hypot(100.0 - x, 50.0 - y)
    d1 = math.hypot(100.0 - ex, 50.0 - ey)
    if ex >= 83.0 and 21.1 <= ey <= 78.9:
        return True
    return d0 > 0 and (d0 - d1) / d0 >= 0.25 and d1 < d0


def pass_flags(ev, x, y, ex, ey, quals):
    f = 0
    if _prog(x, y, ex, ey):
        f |= F_PROG
    if ex >= 66.7:
        f |= F_FINAL3
    if ex >= 83.0 and 21.1 <= ey <= 78.9:
        f |= F_BOX
    if "KeyPass" in quals or "ShotAssist" in quals:
        f |= F_KEY
    if "IntentionalGoalAssist" in quals or "GoalAssist" in quals:
        f |= F_KEY | F_ASSIST
    if quals & {"CornerTaken", "FreekickTaken", "ThrowIn", "GoalKick"}:
        f |= F_SET
    if "Cross" in quals:
        f |= F_CROSS
    # WhoScored x is 0-100 over a 105 m pitch, y over ~68 m
    if math.hypot((ex - x) * 1.05, (ey - y) * 0.68) >= 30.0:
        f |= F_LONG
    if abs(ey - y) >= 40.0:
        f |= F_SWITCH
    return f


def extract_player(match_data, player_id, role="FIELD"):
    """Every event of interest for ONE player in ONE match.

    Returns dict(shots, passes, dribbles, gk, tally). Coordinates stay in raw
    WhoScored 0-100 units on both axes, always oriented so the player attacks to
    the right, which is what the site's pitch renderer expects.
    """
    lg = league_key(match_data.get("league"))
    xg_by_event = match_xg_by_event(match_data)
    shots, passes, dribbles, gk = [], [], [], []
    tally = dict(goals=0, assists=0, shots=0, on_target=0, xg=0.0, xa=0.0,
                 passes=0, passes_ok=0, key_passes=0, dribbles=0, dribbles_ok=0,
                 saves=0, conceded=0, psxg=0.0, high_claims=0, sweeps=0)

    # A keeper's "shots" are the shots he FACED, so we need the opponent's shot
    # events, not his own. Find his side first.
    team_id = None
    for side in ("home", "away"):
        for p in match_data.get(side, {}).get("players", []):
            if p.get("playerId") == player_id:
                team_id = match_data.get(side, {}).get("teamId")
    for ev in match_data.get("events", []):
        dn = _type(ev)
        if dn is None or is_shootout(ev):
            continue
        quals = _quals(ev)
        mine = ev.get("playerId") == player_id
        x = float(ev.get("x", 0.0) or 0.0)
        y = float(ev.get("y", 0.0) or 0.0)
        minute = int(ev.get("minute", 0) or 0)

        if dn in SHOT_TYPES:
            gy, gz = _goal_mouth(ev)
            goal = dn == "Goal" and "OwnGoal" not in quals
            on_t = dn in ("Goal", "SavedShot") and "Blocked" not in quals
            xg = xg_by_event.get(id(ev), 0.0)
            if mine:
                shots.append(dict(x=x, y=y, gy=gy, gz=gz, xg=xg, goal=goal,
                                  on_target=on_t, minute=minute,
                                  body=_body(quals), situation=_situation(quals),
                                  big=bool("BigChance" in quals)))
                tally["shots"] += 1
                tally["xg"] += xg
                tally["goals"] += 1 if goal else 0
                tally["on_target"] += 1 if on_t else 0
            elif role == "GK" and team_id is not None and ev.get("teamId") != team_id:
                # a shot faced: mirror it so the keeper's goal is on the right
                ps = psxg(xg, gy, gz, on_t or goal)
                gk.append(dict(x=x, y=y, gy=gy, gz=gz, xg=xg, psxg=ps,
                               goal=goal, on_target=on_t or goal, minute=minute,
                               body=_body(quals), situation=_situation(quals)))
                if goal:
                    tally["conceded"] += 1
                elif on_t:
                    tally["saves"] += 1
                tally["psxg"] += ps
            continue

        if not mine:
            continue

        if dn == "Pass":
            ex = float(ev.get("endX", x) or 0.0)
            ey = float(ev.get("endY", y) or 0.0)
            ok = _ok(ev)
            flags = pass_flags(ev, x, y, ex, ey, quals)
            xa = _XA.estimate_xa(x, y, ex, ey, quals_of(ev), league=lg) if ok else 0.0
            passes.append(dict(x=x, y=y, ex=ex, ey=ey, ok=ok, flags=flags,
                               minute=minute, xa=xa))
            tally["passes"] += 1
            tally["passes_ok"] += 1 if ok else 0
            tally["xa"] += xa
            if flags & F_KEY:
                tally["key_passes"] += 1
            if flags & F_ASSIST:
                tally["assists"] += 1
        elif dn == "TakeOn":
            dribbles.append(dict(x=x, y=y, ok=_ok(ev), minute=minute))
            tally["dribbles"] += 1
            tally["dribbles_ok"] += 1 if _ok(ev) else 0
        elif role == "GK":
            if dn in ("Claim", "Punch"):
                gk.append(dict(x=x, y=y, gy=None, gz=None, xg=0.0, psxg=0.0,
                               goal=False, on_target=False, minute=minute,
                               body="claim", situation=dn))
                tally["high_claims"] += 1
            elif dn == "KeeperSweeper":
                tally["sweeps"] += 1

    tally["xg"] = round(tally["xg"], 3)
    tally["xa"] = round(tally["xa"], 3)
    tally["psxg"] = round(tally["psxg"], 3)
    return dict(shots=shots, passes=passes, dribbles=dribbles, gk=gk, tally=tally)


def _body(quals):
    return ("right" if "RightFoot" in quals else
            "left" if "LeftFoot" in quals else
            "head" if "Head" in quals else "other")


def _situation(quals):
    return ("penalty" if "Penalty" in quals else
            "freekick" if "DirectFreekick" in quals else
            "corner" if "FromCorner" in quals else
            "setpiece" if "SetPiece" in quals else
            "counter" if "FastBreak" in quals else "open")
