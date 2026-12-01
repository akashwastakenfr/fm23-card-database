#!/usr/bin/env python3
"""Build a FIFA Mobile 23 card database from the FC Prizee card generator.

Fetches the World Cup, TOTS 2023 and Trophy Titan program pages, downloads the
card sprite components (background, animated overlay, badge, flag, render),
pulls full player stats from each player page and writes:

    database.db   SQLite database (downloadable from the static site)
    data.json     same data as JSON, for the static site / other tools
    data.js       window.FM_DB = {...} so the site also works from file://
    assets/       local sprite components

Sources:
  * https://fifaprizee.com/22/ (FC Prizee) - stats and card sprite components
  * https://renderz.app/22/    (RenderZ) - card-specific EA "action shot" renders
Only reads public pages; re-running reuses cached HTML in .cache/.
"""

from __future__ import annotations

import argparse
import hashlib
import html as html_mod
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # Python 3.11+
    import tomllib
except ImportError:  # Python 3.10 fallback for our simple config shape
    tomllib = None

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
CACHE = ROOT / ".cache"
BASE = "https://fifaprizee.com"
RENDERZ = "https://renderz.app"

DEFAULT_PROGRAMS = [
    {"id": 42, "key": "world_cup", "name": "World Cup", "limit": 60},
    {"id": 58, "key": "tots_2023", "name": "TOTS 2023", "limit": 40},
    {"id": 66, "key": "trophy_titan", "name": "Trophy Titan", "limit": 999},
]

DEFAULT_FEATURED_IDS = {
    19800004, 19800083, 19800548, 19801345, 19801397,
    19801659, 19801660, 19801723, 19801724, 19801855, 19801871,
}

CONFIG_PATH = ROOT / "config.toml"

STAT_LABELS = {
    "ACC": "Acceleration", "FIN": "Finishing", "LSA": "Long Shots",
    "PEN": "Penalties", "SPA": "Short Passing", "VIS": "Vision",
    "CUR": "Curve", "DRI": "Dribbling", "AGI": "Agility", "BAL": "Balance",
    "STT": "Shot Power", "AWR": "Awareness", "STR": "Strength",
    "JMP": "Jumping", "SPD": "Sprint Speed", "SHO": "Shooting",
    "POS": "Positioning", "VOL": "Volleys", "LPA": "Long Passing",
    "CRO": "Crossing", "FRK": "Free Kick", "BAC": "Ball Control",
    "REA": "Reactions", "MRK": "Marking", "SLT": "Sliding Tackle",
    "HEA": "Heading", "AGG": "Aggression", "T_OVR": "Overall",
}

UA = {
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
    )
}


def get(url: str, cache_name: str | None = None, retries: int = 3) -> bytes:
    """Fetch a URL with on-disk caching and simple retries."""
    if cache_name:
        cached = CACHE / cache_name
        if cached.exists() and cached.stat().st_size > 0:
            return cached.read_bytes()
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as response:
                data = response.read()
            if cache_name:
                CACHE.mkdir(parents=True, exist_ok=True)
                (CACHE / cache_name).write_bytes(data)
            return data
        except Exception as exc:  # noqa: BLE001 - network best effort
            last = exc
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last}")


def text_of(data: bytes) -> str:
    return data.decode("utf-8", errors="ignore")


def unescape(value: str) -> str:
    return html_mod.unescape(value).strip()


def parse_simple_toml(data: str) -> dict:
    """Minimal TOML reader for config.toml when tomllib is unavailable."""
    result: dict = {"programs": []}
    current: dict | None = None
    key = ""
    for raw in data.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[[") and line.endswith("]]"):
            current = {}
            result.setdefault("programs", []).append(current)
        elif line.startswith("[") and line.endswith("]"):
            current = None
        elif "=" in line:
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if value.startswith("[") and value.endswith("]"):
                parsed = [
                    int(item.strip().strip('"\''))
                    for item in value[1:-1].split(",")
                    if item.strip()
                ]
            elif value.isdigit():
                parsed = int(value)
            elif value in {"true", "false"}:
                parsed = value == "true"
            else:
                parsed = value.strip('"\'')
            if current is not None:
                current[key] = parsed
            elif key == "featured_ids":
                result[key] = parsed
            else:
                result[key] = parsed
    return result


def load_config(path: Path) -> dict:
    """Read config.toml, falling back to sensible defaults for missing keys."""
    if path.exists():
        raw = path.read_text(encoding="utf-8")
        config = tomllib.loads(raw) if tomllib else parse_simple_toml(raw)
    else:
        print(f"[!] {path} not found - using built-in defaults", file=sys.stderr)
        config = {}
    config.setdefault("mode", "selected")
    config.setdefault("fetch_all_cards", False)
    config.setdefault("card_ids", [])
    config.setdefault("featured_ids", sorted(DEFAULT_FEATURED_IDS))
    config.setdefault("programs", DEFAULT_PROGRAMS)
    config["featured_ids"] = set(int(i) for i in config["featured_ids"])
    config["card_ids"] = set(int(i) for i in config["card_ids"])
    return config


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "program"


def discover_programs() -> list[dict]:
    """List every FM23 program visible on the source site."""
    page_html = text_of(get(f"{BASE}/22/programs", "programs.html"))
    matches = re.findall(
        r"href='/22/program\?id=(\d+)'.{0,700}?<h3>([^<]+)</h3>\((\d+) cards\)",
        page_html,
        re.S,
    )
    programs = [
        {"id": int(pid), "key": slugify(name), "name": name.strip(), "limit": 10 ** 9}
        for pid, name, _ in matches
    ]
    seen: set[int] = set()
    unique = []
    for program in programs:
        if program["id"] not in seen:
            seen.add(program["id"])
            unique.append(program)
    return unique


def program_cards(program: dict) -> list[dict]:
    """Return every card listed in a program (all pages)."""
    cards: list[dict] = []
    page = 1
    while True:
        url = f"{BASE}/22/program?id={program['id']}&page={page}"
        page_html = text_of(get(url, f"program_{program['id']}_{page}.html"))
        links = re.findall(r'href="(/22/p/\d+)" class="player-a"', page_html)
        if not links:
            links = re.findall(r"href='(/22/p/\d+)' class=\"player-a\"", page_html)
        if not links:
            break
        for link in links:
            pid = int(link.rsplit("/", 1)[-1])
            # The card block starts at the link; look at the markup after it.
            start = page_html.find(link)
            block = page_html[start:start + 3500]

            def grab(pattern: str, default: str = "") -> str:
                match = re.search(pattern, block, re.S)
                return match.group(1) if match else default

            background = grab(r'alt="Background"[^>]*src="([^"]+)"')
            badge = grab(r'alt="Badge"[^>]*src="([^"]+)"')
            flag = grab(r'alt="Nation Flag"[^>]*src="([^"]+)"')
            render = grab(r"alt=\"Render\"[^>]*onerror=\"this\.src = '([^']+)'\"")
            if not render:
                render = grab(r"onerror=\"this\.src = '([^']*players_23/[^']+)'\"")
            rating = grab(r'class="rating"[^>]*data-init="(\d+)"')
            position = grab(r'class="position"[^>]*>([^<]+)<')
            name = grab(r'class="name_c[^"]*"[^>]*>([^<]+)<')
            color = grab(r'class="rating"[^>]*style="color:([^;\"]+)"')
            anim = grab(r'class="background2 lazy-background" data-src="([^"]+)"')

            if not name or not rating:
                continue
            cards.append({
                "id": pid,
                "program_id": program["id"],
                "program_key": program["key"],
                "name": unescape(name),
                "position": unescape(position),
                "ovr": int(rating),
                "background": background,
                "background_anim": anim,
                "badge": badge,
                "flag": flag,
                "render_url": render,
                "text_color": unescape(color) or "#ffffff",
            })
        if len(links) < 30:
            break
        page += 1
        if page > 60:
            break
    # Highest rated first, stable by name/id for ties.
    cards.sort(key=lambda card: (-card["ovr"], card["name"], card["id"]))
    return cards


def parse_player_detail(pid: int) -> dict:
    page_html = text_of(get(f"{BASE}/22/p/{pid}", f"player_{pid}.html"))

    stats: dict[str, dict] = {}
    for match in re.finditer(
        r"data-value='([^']*)' data-mega-value='([^']*)' data-name='([^']*)'", page_html
    ):
        value, mega, name = match.groups()
        stats.setdefault(name, {"value": value.strip(), "mega": mega.strip()})

    def grab(pattern: str, default: str = "") -> str:
        match = re.search(pattern, page_html, re.S)
        return unescape(match.group(1)) if match else default

    skill_boost = grab(r"<h2>Skill Boost</h2>\s*<div>([^<]+)</div>")
    club = grab(
        r"<span>Club</span></td>\s*<td[^>]*>\s*<span class=\"price-text\">([^<]+)</span>"
    )
    club_logo = grab(
        r"<span>Club</span></td>\s*<td[^>]*>.*?src=\"([^\"]*team_logos[^\"]+)\""
    )

    # Cards with market price data are tradable; otherwise untradeable.
    tradable = 1 if "Price (lowest)" in page_html else 0

    # Nation map lives in the search filter on every player page.
    nation_map: dict[str, str] = {}
    select = re.search(r'<select[^>]*name="nationr"[^>]*>(.*?)</select>', page_html, re.S)
    if select:
        for option in re.finditer(r"<option value='(\d+)'>([^<]+)</option>", select.group(1)):
            nation_map[option.group(1)] = unescape(option.group(2))

    return {
        "stats": stats,
        "skill_boost": skill_boost,
        "club": club,
        "club_logo": club_logo,
        "nation_map": nation_map,
        "tradable": tradable,
    }


def action_shot_url(card_id: int) -> str:
    """Find the card-specific EA 'action shot' render on RenderZ.

    FC Prizee only carries generic standing portraits. RenderZ (which uses the
    same card IDs) exposes the original card art as an <img class="action-shot">
    pointing at EA's CDN, e.g. p158023_TOTT3.png for the 108 World Cup Messi.
    Returns an empty string when no card-specific art is available.
    """
    try:
        page = text_of(get(f"{RENDERZ}/22/player/{card_id}", f"renderz_{card_id}.html"))
    except RuntimeError:
        return ""
    for tag in re.findall(r"<img\b[^>]*>", page):
        if "action-shot" in tag:
            match = re.search(r'src="([^"]+)"', tag)
            if match:
                url = unescape(match.group(1))
                return url.split("?", 1)[0]
    return ""


def download_asset(url: str, kind: str) -> str:
    """Download a sprite into assets/<kind>/ and return its repo-relative path."""
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = BASE + url
    name = url.rsplit("/", 1)[-1].split("?")[0]
    if not name:
        return ""
    folder = ASSETS / kind
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if not target.exists() or target.stat().st_size == 0:
        data = get(url, None)
        target.write_bytes(data)
    return f"assets/{kind}/{name}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_db(cards: list[dict], asset_rows: list[dict], programs: list[dict]) -> None:
    db_path = ROOT / "database.db"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        PRAGMA journal_mode=DELETE;
        CREATE TABLE meta (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE programs (
            id          INTEGER PRIMARY KEY,
            key         TEXT NOT NULL UNIQUE,
            name        TEXT NOT NULL,
            source_url  TEXT NOT NULL,
            card_count  INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE players (
            id              INTEGER PRIMARY KEY,
            program_id      INTEGER NOT NULL REFERENCES programs(id),
            name            TEXT NOT NULL,
            position        TEXT,
            ovr             INTEGER,
            club            TEXT,
            nation          TEXT,
            skill_boost     TEXT,
            height          TEXT,
            weight          TEXT,
            preferred_foot  TEXT,
            weak_foot       TEXT,
            att_work_rate   TEXT,
            def_work_rate   TEXT,
            tradable        INTEGER NOT NULL DEFAULT 0,
            detail_url      TEXT
        );
        CREATE TABLE card_designs (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id       INTEGER NOT NULL UNIQUE REFERENCES players(id),
            background      TEXT,
            background_anim TEXT,
            badge           TEXT,
            flag            TEXT,
            render          TEXT,
            text_color      TEXT
        );
        CREATE TABLE stats (
            player_id   INTEGER NOT NULL REFERENCES players(id),
            code        TEXT NOT NULL,
            label       TEXT NOT NULL,
            value       TEXT,
            mega_value  INTEGER,
            PRIMARY KEY (player_id, code)
        );
        CREATE TABLE assets (
            path        TEXT PRIMARY KEY,
            kind        TEXT NOT NULL,
            source_url  TEXT,
            bytes       INTEGER NOT NULL,
            sha256      TEXT NOT NULL
        );
        CREATE VIEW v_players AS
            SELECT p.id, pr.name AS program, p.name, p.position, p.ovr,
                   p.club, p.nation, p.skill_boost,
                   d.background, d.badge, d.flag, d.render
            FROM players p
            JOIN programs pr ON pr.id = p.program_id
            LEFT JOIN card_designs d ON d.player_id = p.id;
        """
    )

    conn.executemany(
        "INSERT INTO meta(key,value) VALUES (?,?)",
        [
            ("title", "FIFA Mobile 23 Card Database"),
            ("source", "https://fifaprizee.com/22/"),
            ("programs", ", ".join(program["name"] for program in programs)),
            ("cards", str(len(cards))),
            ("schema_version", "1"),
        ],
    )

    for program in programs:
        count = sum(1 for card in cards if card["program_id"] == program["id"])
        conn.execute(
            "INSERT INTO programs(id,key,name,source_url,card_count) VALUES (?,?,?,?,?)",
            (
                program["id"],
                program["key"],
                program["name"],
                f"{BASE}/22/program?id={program['id']}",
                count,
            ),
        )

    for card in cards:
        detail = card.get("detail", {})
        stats = detail.get("stats", {})
        nation_map = detail.get("nation_map", {})
        flag_no = ""
        flag_match = re.search(r"flags_128x128_F_(\d+)\.png", card["flag"])
        if flag_match:
            flag_no = flag_match.group(1)
        conn.execute(
            """INSERT INTO players(
                id,program_id,name,position,ovr,club,nation,skill_boost,
                height,weight,preferred_foot,weak_foot,att_work_rate,
                def_work_rate,tradable,detail_url) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                card["id"],
                card["program_id"],
                card["name"],
                card["position"],
                card["ovr"],
                detail.get("club", ""),
                nation_map.get(flag_no, ""),
                detail.get("skill_boost", ""),
                stats.get("T_HEIGHT", {}).get("value", ""),
                stats.get("T_WEIGHT", {}).get("value", ""),
                stats.get("T_PREFFOOT", {}).get("value", ""),
                stats.get("T_WEAKFOOT", {}).get("value", ""),
                stats.get("T_ATTWORKRATE", {}).get("value", ""),
                stats.get("T_DEFWORKRATE", {}).get("value", ""),
                detail.get("tradable", 0),
                f"{BASE}/22/p/{card['id']}",
            ),
        )
        conn.execute(
            """INSERT INTO card_designs(
                player_id,background,background_anim,badge,flag,render,text_color)
               VALUES (?,?,?,?,?,?,?)""",
            (
                card["id"],
                card["background"],
                card["background_anim"],
                card["badge"],
                card["flag"],
                card["render"],
                card["text_color"],
            ),
        )
        for code, entry in stats.items():
            if code in {"T_HEIGHT", "T_WEIGHT", "T_PREFFOOT", "T_WEAKFOOT",
                        "T_ATTWORKRATE", "T_DEFWORKRATE", "TOTAL",
                        "SHOOTING", "AGILITY", "PHYSICAL", "PACE",
                        "PASSING", "DEFENDING"}:
                continue
            mega = entry["mega"]
            conn.execute(
                "INSERT INTO stats(player_id,code,label,value,mega_value) "
                "VALUES (?,?,?,?,?)",
                (
                    card["id"],
                    code,
                    STAT_LABELS.get(code, code),
                    entry["value"],
                    int(mega) if mega.isdigit() else None,
                ),
            )

    conn.executemany(
        "INSERT INTO assets(path,kind,source_url,bytes,sha256) VALUES (?,?,?,?,?)",
        asset_rows,
    )
    conn.commit()
    conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the FIFA Mobile 23 card database")
    parser.add_argument(
        "--config", type=Path, default=CONFIG_PATH,
        help="config file (default: config.toml in the repo root)",
    )
    args = parser.parse_args()
    config = load_config(args.config)

    ASSETS.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)

    if config["mode"] == "all_programs":
        programs = discover_programs()
        config["fetch_all_cards"] = True
        print(f"[*] Mode=all_programs: {len(programs)} programs discovered", flush=True)
    else:
        programs = config["programs"]

    wanted = config["card_ids"]
    found_ids: set[int] = set()
    selected: list[dict] = []
    seen_ids: set[int] = set()

    for program in programs:
        print(f"[*] {program['name']}: fetching program pages ...", flush=True)
        cards = program_cards(program)
        if wanted:
            picked = [card for card in cards if card["id"] in wanted]
        elif config["fetch_all_cards"]:
            picked = cards
        else:
            limit = int(program.get("limit", 10 ** 9))
            picked = cards[:limit]
        if not wanted and config["featured_ids"]:
            already = {card["id"] for card in picked}
            picked.extend(
                card for card in cards
                if card["id"] in config["featured_ids"] and card["id"] not in already
            )
        print(f"    {len(cards)} cards found, keeping {len(picked)}", flush=True)
        for card in picked:
            found_ids.add(card["id"])
            if card["id"] not in seen_ids:
                seen_ids.add(card["id"])
                selected.append(card)

    if wanted:
        missing = sorted(wanted - found_ids)
        if missing:
            print(f"[!] Requested card IDs not found in these programs: {missing}", flush=True)

    print(f"[*] Fetching details for {len(selected)} players ...", flush=True)
    for index, card in enumerate(selected, 1):
        card["detail"] = parse_player_detail(card["id"])
        # Card-specific artwork (trophy celebrations, golden boots, etc.)
        card["generic_render_url"] = card["render_url"]
        shot = action_shot_url(card["id"])
        if shot:
            card["render_url"] = shot
        if index % 25 == 0:
            print(f"    {index}/{len(selected)}", flush=True)

    print("[*] Downloading sprite components ...", flush=True)
    asset_paths: dict[str, dict] = {}
    # destination field -> (source field on the card, asset folder)
    kinds = {
        "background": ("background", "backgrounds"),
        "background_anim": ("background_anim", "anim"),
        "badge": ("badge", "badges"),
        "flag": ("flag", "flags"),
        "render": ("render_url", "renders"),
    }
    for index, card in enumerate(selected, 1):
        for field, (source_field, kind) in kinds.items():
            url = card.get(source_field) or ""
            if not url:
                card[field] = ""
                continue
            try:
                path = download_asset(url, kind)
            except RuntimeError:
                if field != "render" or not card.get("generic_render_url"):
                    raise
                # Rare missing action shot: fall back to the generic portrait.
                url = card["generic_render_url"]
                path = download_asset(url, kind)
            card[field] = path
            if path and path not in asset_paths:
                local = ROOT / path
                asset_paths[path] = {
                    "path": path,
                    "kind": kind,
                    "source_url": url,
                    "bytes": local.stat().st_size,
                    "sha256": sha256(local),
                }
        if index % 25 == 0:
            print(f"    {index}/{len(selected)}", flush=True)

    asset_rows = [
        (row["path"], row["kind"], row["source_url"], row["bytes"], row["sha256"])
        for row in asset_paths.values()
    ]

    # Site payload: compact rows, stats keyed by code.
    payload = {
        "title": "FIFA Mobile 23 Card Database",
        "source": "https://fifaprizee.com/22/",
        "art_source": "https://renderz.app/22/",
        "programs": [
            {"id": p["id"], "key": p["key"], "name": p["name"]} for p in programs
        ],
        "players": [
            {
                "id": c["id"],
                "program": c["program_key"],
                "name": c["name"],
                "position": c["position"],
                "ovr": c["ovr"],
                "club": c["detail"].get("club", ""),
                "nation": "",
                "skill_boost": c["detail"].get("skill_boost", ""),
                "tradable": bool(c["detail"].get("tradable", 0)),
                "background": c["background"],
                "background_anim": c["background_anim"],
                "badge": c["badge"],
                "flag": c["flag"],
                "render": c["render"],
                "text_color": c["text_color"],
                "stats": {
                    code: entry["value"]
                    for code, entry in c["detail"].get("stats", {}).items()
                    if code in STAT_LABELS
                },
            }
            for c in selected
        ],
    }
    # Resolve nation from the flag id now that the real flag path is known.
    for card, row in zip(selected, payload["players"]):
        flag_match = re.search(r"F_(\d+)\.png", card["flag"])
        if flag_match:
            row["nation"] = card["detail"].get("nation_map", {}).get(
                flag_match.group(1), row["nation"]
            )

    (ROOT / "data.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (ROOT / "data.js").write_text(
        "window.FM_DB = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )

    build_db(selected, asset_rows, programs)

    print(
        f"[✓] Done: {len(selected)} players, {len(asset_rows)} assets, "
        f"database.db = {(ROOT / 'database.db').stat().st_size:,} bytes"
    )


if __name__ == "__main__":
    main()
