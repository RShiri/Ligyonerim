# CLAUDE.md — LIGYONERIM project guide (read this first)

**Israeli legionnaires analytics.** Four tracked players, one static Hebrew site, one
Python pipeline. Ported from XLALIGA / XWORLDCUPTWIT, with one structural change: the
central entity is a **player**, not a match or a league.

- **Live site:** https://rshiri.github.io/Ligyonerim/ (root `index.html` redirects to `site/`)
- **GitHub:** https://github.com/RShiri/Ligyonerim
- **Full plan (Hebrew):** `PLAN.md`

## CURRENT STATE (2026-08)

- **Pipeline and site are complete.** Every builder runs; the site renders all views.
- **The shipped data is DEMO data.** The build environment blocks egress to
  `fotmob.com`, `whoscored.com`, `understat.com` and `fbref.com`, so no real scrape was
  ever run here. Files carry `provenance: "demo"`, `build_index.py` sets a top-level
  `demo: true`, and the site shows a red banner plus a per-panel badge. Replacing it is
  two commands (below) — nothing about the demo data is load-bearing.
- **Player/club facts in `legion/players.py` are real** and were verified from public
  reporting in Aug 2026 (see `DATA_SOURCES.md`): Gloukh at Ajax, Solomon to West Ham,
  Khalaili to Crystal Palace, Peretz at Southampton.

## Repo layout

```
index.html                 redirect → site/
site/                      the website (static, no build step)
  index.html               hub: four player cards + career timeline
  player.html              per-player dashboard (?p=<slug>&s=<season>)
  compare.html             percentile comparison + head-to-head
  js/core.js               array schema, data loading, chrome, tooltips
  js/pitch.js              SVG pitch, arrows, dots, heat grid, goal frame
  js/hub.js js/player.js js/compare.js
  css/styles.css
  data/                    ← generated; the only thing the pipeline publishes
    _index.js              who/when/headline totals + the demo flag
    <slug>/<season>.js     one season: totals, matches, packed event arrays
    _peers/<league>_<season>.js   peer pool for the compare page
legion/                    the pipeline (see README for the commands)
xg_core/                   pass-level xA model  (vendored from XLALIGA)
xg_core_v3/                23-feature xG model  (vendored from XLALIGA)
```

## Data model

Three layers, cheapest first:

1. **Profile** (`fotmob.py`, no browser) — career/season totals per competition.
2. **Schedule** — the club's fixture list, walked per spell.
3. **Events** (`scrape_whoscored.py`, needs Chrome) — the only layer that can draw maps.

Raw scrapes live in `legion/matches/<slug>/<season>/<id>.json` and are **git-ignored**
(megabytes per match). What ships is the derived `site/data/<slug>/<season>.js`.

Event arrays are packed positional arrays, not objects — a winger's season is ~2500
passes and named keys would multiply the payload several times over. The layouts are
defined once in `legion/build_player_data.py` (`SHOT_COLS` / `PASS_COLS` / `DRIB_COLS` /
`GK_COLS`) and mirrored in `site/js/core.js` (`SHOT` / `PASS` / `DRIB` / `GK`).
**Change one, change the other** — nothing enforces it at run time.

## How to refresh

```bash
py legion/fotmob.py --resolve --profile --all
py legion/scrape_whoscored.py --all --season 2026-27      # ~20-40 min per player-season
py legion/build_player_data.py && py legion/build_compare.py && py legion/build_index.py
py legion/git_ops.py -m "refresh 2026-27"                  # or commit by hand
```

## Gotchas (hard-won — don't re-break these)

- **A season is not one club.** Peretz's 2025/26 is Hamburger SV then Southampton. The
  registry models this as multiple `spells` in one season, the scraper walks both
  fixture lists, and the builder merges them sorted by date. Any code that assumes
  `season → one club` will silently drop half his season.
- **Peretz is a keeper, and that is a quarter of the site.** `role: "GK"` swaps the
  whole panel set (shots faced with PSxG, distribution map) and changes which shot
  events matter — his page reads the *opponents'* shots, not his own.
- **Cross-source ids are explicit, never fuzzy-matched.** FotMob, WhoScored and
  Understat all transliterate these names differently. `players.py` holds a per-source
  id; resolvers write back into `players_ids.json`. Do not add a name-similarity match.
- **xG must be scored a whole match at a time.** Five of the v3 model's features come
  from the assisting pass, so `match_xg_by_event(match_data)` scores once and callers
  read back **by `id(event)`** — WhoScored's `eventId` is not unique inside a match and
  a dict keyed on it silently drops shots.
- **PSxG is derived, not trained.** It is calibrated pre-shot xG scaled by where the
  ball crossed the line (see `xg_model.psxg`). Honest, useful, and clearly documented
  as such — do not relabel it as a trained post-shot model.
- **xG/xA artifacts are copies.** Retrain in XLALIGA (`xg_core/train_xa.py`,
  `xg_core_v3`'s training CLI) and copy `xg_core/` + `xg_core_v3/` here, so all three
  sites stay on identical calibration.
- **undetected-chromedriver breaks on recent Chrome.** The scraper defaults to plain
  Selenium and opts into uc only with `LEGION_USE_UC=1`. Keep the broad `except`.
- **The peer pool is only as wide as the scrape.** `build_compare.py` aggregates every
  player seen in the matches we scraped — that is most of a league's starters, not the
  whole league. The pool file carries `matches`/`teams` and the page prints the
  coverage. Don't present it as league-wide.
- **The demo generator does not use the real xG model.** `make_demo_data._shot_xg_shape`
  is a transparent distance/angle curve on purpose: running the calibrated model over
  fabricated coordinates would dress invented numbers in its authority.

## Ideas / next steps

- Add Understat as a second xG source for cross-checking (its per-shot xG covers the
  big five leagues; Belgium and Austria it does not).
- Club crests and player photos on the hub cards.
- A national-team view — all four appear for Israel, and those matches are scrapable
  the same way.
- Per-match PNG infographics, the way `laliga/renderer.py` does it in XLALIGA.
