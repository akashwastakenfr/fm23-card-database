# FIFA Mobile 23 Card Database

A compact, reproducible database of FIFA Mobile 23 cards from three programs:

- **World Cup** — 63 cards (including the Messi, Neymar Jr and Ronaldo cards listed below)
- **TOTS 2023** — 40 cards
- **Trophy Titan** — 9 cards

Every card has its identity, club, nation, skill boost, OVR, **tradable/untradable** status,
27+ individual stats, and the original card sprite paths (background, animated overlay, badge,
flag and player render). The static site in the repo root browses this data and offers the
SQLite file as a download.

> Pelé is **not** in the World Cup, TOTS 2023 or Trophy Titan program listings on the source
> site, so he is not in this build. Cards that look identical in the source (for example Donovan
> or Dudek) are separate tradable/untradable variants and are kept as separate rows.

## What's in the repo

| File | Purpose |
| --- | --- |
| `database.db` | SQLite database — the main deliverable, downloadable from the site |
| `data.json`, `data.js` | Same data as JSON / a `window.FM_DB` script for the static site |
| `assets/` | Downloaded sprites: `backgrounds/`, `anim/`, `badges/`, `flags/`, `renders/`, `fonts/` |
| `index.html`, `style.css`, `app.js` | The static website (search, filters, card viewer) |
| `config.toml` | Choose which programs/cards the scraper fetches (edit before running) |
| `scripts/build_database.py` | Scraper + database builder (Python 3 standard library only) |
| `.github/workflows/update-database.yml` | Optional weekly rebuild automation on GitHub |

## Install / use the database

### 1. Download

Use the **Download database.db** button on the site, or grab `database.db` from this repo.

### 2. Open it

With the SQLite CLI:

```sh
sqlite3 database.db
sqlite> .tables
sqlite> SELECT program, name, position, ovr FROM v_players ORDER BY ovr DESC LIMIT 10;
```

With Python (no extra packages):

```python
import sqlite3
con = sqlite3.connect("database.db")
for row in con.execute(
    "SELECT name, ovr, club, nation FROM players ORDER BY ovr DESC LIMIT 5"
):
    print(row)
```

With a GUI: open `database.db` in [DB Browser for SQLite](https://sqlitebrowser.org/) or
[SQLiteStudio](https://sqlitestudio.pl/).

### 3. Implement it in your own app

Point your SQLite driver at `database.db`. The useful tables/view are:

- `players` — `id`, `program_id`, `name`, `position`, `ovr`, `club`, `nation`, `skill_boost`,
  `tradable` (1 = tradable, 0 = untradable), physical attributes, `detail_url`
- `programs` — program id, key, name and source URL
- `card_designs` — sprite file paths and card text colour, keyed by `player_id`
- `stats` — one row per player per stat: `code`, `label`, `value`, `mega_value`
- `v_players` — convenience view joining players, programs and designs

Example — all stats for one player:

```sql
SELECT s.code, s.label, s.value, s.mega_value
FROM stats s WHERE s.player_id = 19801855 ORDER BY s.code;
```

Join the view to the sprites to render a card yourself:

```sql
SELECT p.name, p.ovr, d.background, d.background_anim, d.badge, d.flag, d.render
FROM players p JOIN card_designs d ON d.player_id = p.id
WHERE p.program_id = 42;
```

The `assets` table records the source URL, byte size and SHA-256 of every downloaded sprite,
so you can verify or re-download them independently.

## Scrape / rebuild the data

Requirements: Python 3.10+ (standard library only — no `pip install`), network access.

```sh
cd fm-db
python3 scripts/build_database.py
# or use a different config:
python3 scripts/build_database.py --config my-config.toml
```

### Choose the cards you want with `config.toml`

The script reads `config.toml` in the repo root on **every run**. Edit it before running —
nothing else needs changing.

| Setting | What it does |
| --- | --- |
| `mode = "selected"` | Use only the `[[programs]]` listed in the config (default) |
| `mode = "all_programs"` | Discover **every FM23 program** on the site and fetch all their cards |
| `fetch_all_cards = true` | Ignore each program's `limit` and take every card in that program |
| `card_ids = [...]` | Fetch only these exact card IDs; the limits and `featured_ids` are ignored |
| `featured_ids = [...]` | Always include these IDs even if they fall outside a program's limit |
| `[[programs]]` `id/key/name/limit` | Program ID on FC Prizee, short key, display name, and how many top-OVR cards to keep |

Common recipes:

**Only specific cards you need** — set `mode = "selected"` and list their IDs:

```toml
mode = "selected"
card_ids = [19801855, 19801659, 19801660]   # Messi 108, Ronaldo 106, Neymar 106
```

**Every card from a chosen program** — set `fetch_all_cards = true`:

```toml
mode = "selected"
fetch_all_cards = true
[[programs]]
id = 42
key = "world_cup"
name = "World Cup"
limit = 0        # ignored when fetch_all_cards = true
```

**Every FM23 card on the site** — 47 programs, ~31,590 cards; this takes a long time, creates
a large `assets/` folder and a large database (and much more `.cache/`):

```toml
mode = "all_programs"
```

The script prints how many cards it found/kept and warns about any `card_ids` it couldn't
locate in the chosen programs.

The rest of the pipeline is the same regardless of configuration:

1. Reads all pages of each chosen program listing from [FC Prizee](https://fifaprizee.com/22/).
2. Keeps cards per the rules above (highest OVR first, plus any featured IDs).
3. Fetches each player's detail page: 41 attributes, skill boost, club, nation (mapped from
   the flag number) and tradable status (detected from market price data).
4. Looks up each card's original "action shot" render (trophy celebrations, golden boots,
   etc.) on [RenderZ](https://renderz.app/22/), downloading the image from EA's CDN. Falls
   back to the generic portrait if a card has no special art.
5. Downloads card sprites into `assets/` and records their hashes.
6. Writes `data.json`, `data.js` and `database.db` from scratch.

Raw HTML is cached in `.cache/` (git-ignored), so re-runs are fast and resilient. To force a
fresh scrape, delete `.cache/`. The website itself also lets a visitor choose cards live via
its search box and program filter — the config controls what exists in the database.

On GitHub, `.github/workflows/update-database.yml` runs the same command every Monday at 04:00
UTC and commits any changes. It can also be triggered manually from the Actions tab.

## Host the site on GitHub Pages

1. Push this repository to GitHub.
2. **Settings → Pages → Build and deployment**: Source = **Deploy from a branch**, branch
   `main`, folder `/root`. Save.
3. The empty `.nojekyll` file makes GitHub serve the `assets/` folders as-is.
4. The header download button points at `database.db` in the repo root.

Local preview: `python3 -m http.server 8000`, then open `http://localhost:8000`.

## License, credits & disclaimer

This project is **not public-domain**. See [LICENSE](LICENSE) for the full terms:

- Personal, non-commercial use is allowed **only with clear credit** to
  `akashwastakenfr – FIFA Mobile 23 Card Database`.
- **No distribution, mirroring or republishing** of the database, sprites or site without
  proper credit and prior written permission.
- **Commercial use requires a paid licence** — contact `akashwastakenfr@gmail.com`.

Third-party data and sprites come from [FC Prizee](https://fifaprizee.com/22/), with
card-specific action-shot renders via [RenderZ](https://renderz.app/22/); see
[ATTRIBUTION.md](ATTRIBUTION.md). FIFA Mobile 23 and all associated names, logos and artwork
belong to EA Sports and their respective owners. This is an unofficial reference project, not
affiliated with EA or FIFA.
