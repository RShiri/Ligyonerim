#!/usr/bin/env python3
"""The registry: who we track, and where each source knows them by.

Everything in the pipeline keys off `PLAYERS`. A player is a slug plus a per-source
id plus a season timeline. Cross-source matching by NAME is deliberately avoided —
FotMob spells "Anan Khalaili", WhoScored spells "Anan Khalayli", Understat spells it
a third way, and a fuzzy matcher would happily bind the wrong Israeli winger. Every
source gets an explicit id; a missing id means "not scrapable from that source yet",
not "guess".

The `spells` timeline is the other half of the model. A season is NOT one club: Daniel
Peretz played 2025/26 at Hamburger SV and then at Southampton, and the season page has
to show both segments and a combined total. Each spell carries its own club, league and
(once known) the club's id at each source, because the match schedule is fetched per
club, not per player.

`aliases` is the one place a NAME is allowed to identify a player: the exact spellings
under which the sibling sites (XLALIGA, XEPL) publish him, used by `sync_siblings.py`
only when the WhoScored id is still unknown, and only as a whole-string match after
accent folding. Add a spelling when a sibling prints one we do not list; never widen
this into a similarity match. A player matched by alias gets his WhoScored id written
back into `players_ids.json`, after which the id is what identifies him.

Source ids marked `None` below are filled by `legion/fotmob.py --resolve`, which runs
FotMob's search endpoint once per player and writes the ids back into this file's
companion `players_ids.json`. Nothing here is invented: the club/league/season facts
were verified from public reporting in Aug 2026 (see DATA_SOURCES.md); the numeric
per-source ids are resolved at run time on a machine that can reach the sources.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IDS_FILE = os.path.join(HERE, "players_ids.json")

# The season we consider "current". Kept explicit rather than derived from the clock:
# a European season straddles the new year, and mid-August is exactly the ambiguous
# window where date maths gets it wrong.
CURRENT_SEASON = "2026-27"


def _spell(season, club, league, country, from_month=None, to_month=None, note=None):
    """One continuous stretch at one club inside one season."""
    return {
        "season": season, "club": club, "league": league, "country": country,
        "from": from_month, "to": to_month, "note": note,
        "fotmob_team": None, "whoscored_team": None,
    }


PLAYERS = {
    "solomon": {
        "slug": "solomon",
        "name_he": "מנור סולומון",
        "name_en": "Manor Solomon",
        "short_he": "סולומון",
        "role": "WING",                      # attacking winger, both flanks
        "pos_he": "כנף",
        "foot": "right",
        "born": "1999-07-24",
        "nat": "ISR",
        "accent": "#7c3aed",
        "ids": {"fotmob": 822237, "whoscored": 345022, "understat": None,
                "fbref": "886f9aac", "transfermarkt": 396638},
        "aliases": ["Manor Solomon"],
        "spells": [
            _spell("2026-27", "West Ham United", "Championship", "ENG",
                   note="עבר מטוטנהאם באוגוסט 2026, אחרי ירידת ווסטהאם"),
            _spell("2025-26", "Villarreal", "La Liga", "ESP", to_month=1,
                   note="השאלה מטוטנהאם, מחצית ראשונה"),
            _spell("2025-26", "Fiorentina", "Serie A", "ITA", from_month=1,
                   note="השאלה מטוטנהאם, מחצית שנייה"),
            _spell("2024-25", "Leeds United", "Championship", "ENG", note="השאלה מטוטנהאם"),
            _spell("2023-24", "Tottenham Hotspur", "Premier League", "ENG"),
            _spell("2022-23", "Fulham", "Premier League", "ENG", note="השאלה משחטאר"),
        ],
    },
    "peretz": {
        "slug": "peretz",
        "name_he": "דניאל פרץ",
        "name_en": "Daniel Peretz",
        "short_he": "פרץ",
        "role": "GK",                        # drives a completely different page
        "pos_he": "שוער",
        "foot": "right",
        "born": "2000-07-10",
        "nat": "ISR",
        "accent": "#0ea5e9",
        "ids": {"fotmob": None, "whoscored": None, "understat": None,
                "fbref": None, "transfermarkt": None},
        "aliases": ["Daniel Peretz"],
        "spells": [
            _spell("2026-27", "Southampton", "Championship", "ENG",
                   note="נרכש מבאיירן ביוני 2026"),
            _spell("2025-26", "Hamburger SV", "Bundesliga", "GER",
                   to_month=1, note="השאלה מבאיירן, מחצית ראשונה"),
            _spell("2025-26", "Southampton", "Championship", "ENG",
                   from_month=1, note="השאלה מבאיירן, מחצית שנייה"),
            _spell("2024-25", "Bayern Munich", "Bundesliga", "GER"),
            _spell("2023-24", "Bayern Munich", "Bundesliga", "GER"),
        ],
    },
    "khalaili": {
        "slug": "khalaili",
        "name_he": "ענאן חלאילי",
        "name_en": "Anan Khalaili",
        "short_he": "חלאילי",
        "role": "WING",                      # winger who also covers full-back
        "pos_he": "כנף / מגן",
        "foot": "left",
        "born": "2004-11-08",
        "nat": "ISR",
        "accent": "#ef4444",
        "ids": {"fotmob": None, "whoscored": None, "understat": None,
                "fbref": "638ddf68", "transfermarkt": 945021},
        "aliases": ["Anan Khalaili", "Anan Khalayli"],
        "spells": [
            _spell("2026-27", "Crystal Palace", "Premier League", "ENG",
                   note="נרכש מיוניון סן־ז׳ילואז באוגוסט 2026"),
            _spell("2025-26", "Union Saint-Gilloise", "Belgian Pro League", "BEL"),
            _spell("2024-25", "Union Saint-Gilloise", "Belgian Pro League", "BEL"),
            _spell("2023-24", "Maccabi Haifa", "Ligat haAl", "ISR"),
        ],
    },
    "gloukh": {
        "slug": "gloukh",
        "name_he": "אוסקר גלוך",
        "name_en": "Oscar Gloukh",
        "short_he": "גלוך",
        "role": "AM",                        # number 10 / attacking midfield
        "pos_he": "קשר התקפי",
        "foot": "left",
        "born": "2004-05-06",
        "nat": "ISR",
        "accent": "#22c55e",
        "ids": {"fotmob": 1337911, "whoscored": None, "understat": None,
                "fbref": None, "transfermarkt": 930571},
        "aliases": ["Oscar Gloukh"],
        "spells": [
            _spell("2026-27", "Ajax", "Eredivisie", "NED"),
            _spell("2025-26", "Ajax", "Eredivisie", "NED"),
            _spell("2024-25", "Red Bull Salzburg", "Austrian Bundesliga", "AUT"),
            _spell("2023-24", "Red Bull Salzburg", "Austrian Bundesliga", "AUT"),
            _spell("2022-23", "Red Bull Salzburg", "Austrian Bundesliga", "AUT",
                   from_month=1, note="הצטרף בינואר 2023"),
            _spell("2022-23", "Maccabi Tel Aviv", "Ligat haAl", "ISR", to_month=1),
        ],
    },
}

ORDER = ["gloukh", "solomon", "khalaili", "peretz"]


def load_resolved_ids():
    """Merge ids resolved at run time (players_ids.json) over the static defaults.

    The file is written by `fotmob.py --resolve` and is intentionally NOT required:
    the ids we already verified stay in this module, the rest are filled in on a
    machine that can reach the sources.
    """
    if not os.path.exists(IDS_FILE):
        return PLAYERS
    try:
        extra = json.load(open(IDS_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return PLAYERS
    for slug, ids in (extra.get("ids") or {}).items():
        if slug in PLAYERS:
            PLAYERS[slug]["ids"].update({k: v for k, v in ids.items() if v})
    for slug, spells in (extra.get("teams") or {}).items():
        if slug not in PLAYERS:
            continue
        for sp in PLAYERS[slug]["spells"]:
            key = sp["season"] + "|" + sp["club"]
            if key in spells:
                sp.update(spells[key])
    return PLAYERS


def get(slug):
    return load_resolved_ids()[slug]


def seasons_of(slug):
    """Season keys for a player, newest first, de-duplicated across spells."""
    out = []
    for sp in PLAYERS[slug]["spells"]:
        if sp["season"] not in out:
            out.append(sp["season"])
    return out


def spells_in(slug, season):
    """Every club stretch a player had inside one season, in chronological order."""
    got = [sp for sp in PLAYERS[slug]["spells"] if sp["season"] == season]
    return sorted(got, key=lambda s: s["from"] or 0)


def all_seasons():
    """Union of every season we track, newest first."""
    got = set()
    for p in PLAYERS.values():
        got.update(sp["season"] for sp in p["spells"])
    return sorted(got, reverse=True)


def raw_dir(slug, season):
    return os.path.join(HERE, "matches", slug, season)


if __name__ == "__main__":
    for slug in ORDER:
        p = PLAYERS[slug]
        print(f"{p['name_en']:16s} {p['role']:5s} " + ", ".join(seasons_of(slug)))
