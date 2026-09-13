# CLAUDE.md — LIGYONERIM project guide (read this first)

**Israeli legionnaires analytics.** Four tracked players, one static Hebrew site, one
Python pipeline. Ported from XLALIGA / XWORLDCUPTWIT, with one structural change: the
central entity is a **player**, not a match or a league.

- **Live site:** https://rshiri.github.io/Ligyonerim/ (root `index.html` redirects to `site/`)
- **GitHub:** https://github.com/RShiri/Ligyonerim
- **Full plan (Hebrew):** `PLAN.md`

## CURRENT STATE (2026-09)

- **Pipeline and site are complete.** Every builder runs; the site renders all views.
- **Three player-seasons are REAL, synced from the sibling sites.** XLALIGA and XEPL
  scrape whole leagues and publish derived per-match files; `legion/sync_siblings.py`
  rebuilds any of our player-seasons they cover (Solomon: Fulham 22/23 and Tottenham
  23/24 from XEPL, Villarreal 25/26 from XLALIGA) plus league-wide peer pools for the
  compare page. **`.github/workflows/sync-siblings.yml` runs it daily** and commits to
  `main` when anything changed — this is the only automatic refresh the site has.
  Khalaili's Crystal Palace 26/27 appears by itself once XEPL scrapes that season.
- **Everything else is still DEMO data.** The build environment blocks egress to
  `fotmob.com`, `whoscored.com`, `understat.com` and `fbref.com`, so no real scrape was
  ever run here. Demo files carry `provenance: "demo"`; `build_index.py` sets
  `demo: true` + `mixed: true`, and the site shows the red banner plus a per-panel badge
  on demo seasons only. Replacing the rest is two commands (below).
- **Player/club facts in `legion/players.py` are real** and were verified from public
  reporting in Aug–Sep 2026 (see `DATA_SOURCES.md`): Gloukh at Ajax, Solomon to West
  Ham (in the **Championship** — West Ham went down in 25/26), Khalaili to Crystal
  Palace, Peretz at Southampton. Solomon's 25/26 is two spells: Villarreal, then
  Fiorentina from January.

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
  sync_siblings.py         rebuild our seasons from XLALIGA / XEPL's published match files
  siblings/                sparse checkouts of those repos (git-ignored, ~700 MB)
.github/workflows/
  sync-siblings.yml        daily: sync → build_index → commit to main if changed
xg_core/                   pass-level xA model  (vendored from XLALIGA)
xg_core_v3/                23-feature xG model  (vendored from XLALIGA)
```

## Data model

Four layers, cheapest first:

0. **Sibling sites** (`sync_siblings.py`, no browser, no scraping) — XLALIGA and XEPL
   already hold WhoScored-derived per-match files (`<dashboard>/matches_detail/<id>.js`:
   every shot with v3 xG + goal-mouth spot, every pass with end point and
   key/assist/cross/through flags, take-ons, line-ups with minutes and ratings) and a
   `players.js` keyed by WhoScored player id. That is enough to feed
   `build_player_data.assemble()` directly, so any of ours in La Liga or the Premier
   League never needs the layers below.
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

From the siblings (what the daily workflow does; works anywhere with git + Python):

```bash
py legion/sync_siblings.py --fetch      # sparse-clone/update XLALIGA + XEPL, rebuild covered seasons
py legion/build_index.py
```

Everything else needs a machine with Chrome and open egress:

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
- **The sibling sync identifies a player by id, then by exact alias — never by
  similarity.** `players.js` in the siblings carries WhoScored ids; `players.py` has
  `aliases`, the exact spellings the siblings print, used only while the id is unknown
  and written back to `players_ids.json` on first hit. Add a spelling if a sibling
  prints one we do not list (they strip accents, not fold them: Ødegaard → "degaard").
- **Synced xG is the sibling's; synced xA is rescaled.** The sibling ran the same
  `xg_core_v3` over the full event stream, so its per-shot xG is taken verbatim. It only
  publishes per-player, per-match xA totals, but the chance-creation map needs per-pass
  xA — so each pass is scored with the vendored `xg_core` model from geometry + the four
  qualifiers the sibling kept, then the match's passes are scaled to sum to the
  sibling's figure. Totals agree with the sibling site; the split is an estimate.
- **Do not stamp volatile facts into synced files.** `source` on a synced document is
  just `{sibling, repo}`; the sibling's commit is printed in the run log. Stamping the
  commit or a sync date would make the daily job commit churn on every sibling push.
  `build_index.py` keeps its old `built` timestamp for the same reason when nothing
  else changed.
- **XLALIGA's match files still say `stage: "Group Stage"`** (World Cup heritage).
  The sync labels competitions from its own `SIBLINGS` table, never from that field.
- **Sibling peer pools are league-wide (380 matches), scraped pools are not.** Both use
  the same file format; the page prints the match count either way. Solomon is absent
  from his own La Liga pool because 181 minutes is under the 450-minute floor — that is
  the rule working, not a bug.
- **The compare page picks the pool from the season's matches, not the last spell.**
  Solomon 25/26 lists Villarreal then Fiorentina but only has La Liga matches, so
  `compare.js` uses the most common `comp`/`club` in the match table.
- **The demo generator does not use the real xG model.** `make_demo_data._shot_xg_shape`
  is a transparent distance/angle curve on purpose: running the calibrated model over
  fabricated coordinates would dress invented numbers in its authority.

## Ideas / next steps

- Have XLALIGA / XEPL fire a `repository_dispatch` at this repo after their own pushes,
  so the sync runs minutes after a scrape instead of on the next daily tick.
- Gloukh (Eredivisie), Peretz (Bundesliga / Championship) and Khalaili (Belgium) have no
  sibling site; a scrape is still the only way to get them off demo data.
- Add Understat as a second xG source for cross-checking (its per-shot xG covers the
  big five leagues; Belgium and Austria it does not).
- Club crests and player photos on the hub cards.
- A national-team view — all four appear for Israel, and those matches are scrapable
  the same way.
- Per-match PNG infographics, the way `laliga/renderer.py` does it in XLALIGA.
