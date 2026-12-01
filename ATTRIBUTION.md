# Attribution

## Data and card sprites

All player card data and card sprite components in this repository were fetched from:

- **FC Prizee** — https://fifaprizee.com/22/ — stats and card sprite components
- **RenderZ** — https://renderz.app/22/ — card-specific "action shot" renders

Specific sources used by `scripts/build_database.py`:

- Program listings: `https://fifaprizee.com/22/program?id=42` (World Cup),
  `?id=58` (TOTS 2023), `?id=66` (Trophy Titan)
- Player detail pages: `https://fifaprizee.com/22/p/<id>`
- Static sprites: `https://fifaprizee.com/assets/cards/download_22/...`
- Card-specific renders: scraped from `https://renderz.app/22/player/<id>` and downloaded
  from EA's CDN (`https://eaassets-a.akamaihd.net/fifa/u/f/fm22/prod/s/static/players/players_23/...`,
  e.g. `p158023_TOTT3.png`, `p231747_TOTT2.png`). These are the original pose renders
  (World Cup trophy celebrations, golden boot, etc.).

Each downloaded file's origin URL and SHA-256 hash is recorded in the `assets` table of
`database.db`.

## Ownership

FIFA Mobile 23 and all associated names, logos, player likenesses and card artwork are
trademarks or copyrighted works of EA Sports, FIFA, FIFPRO, the respective clubs and leagues.
This repository is an unofficial, non-commercial reference and preservation project. It is not
endorsed by, affiliated with, or sponsored by EA Sports or FIFA.

The website code, database schema and build script in this repository are original work.
