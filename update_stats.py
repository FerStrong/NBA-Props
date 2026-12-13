#!/usr/bin/env python3
"""Daily NBA game-log updater. Writes site/data/players.json + status.json for the Prop Lab page.
Sources (set "source" in config.json):
  espn          free, no key. Uses ESPN's unofficial game-log endpoint (not an official API).
  balldontlie   paid plan + key in the BALLDONTLIE_API_KEY environment variable (never written to a file).
Uses only the Python standard library."""
import json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "site" / "data"
BASE = "https://api.balldontlie.io/v1"
SOURCE = "BALLDONTLIE API (api.balldontlie.io)"
ESPN_STYLE = {"GSW": "GS", "UTA": "UTAH", "NYK": "NY", "NOP": "NO", "SAS": "SA", "WAS": "WSH"}
RPM = max(1, int(os.environ.get("RPM", "5")))  # requests per minute; 5 fits the free trial, use 60 on ALL-STAR
_last = [0.0]


def api(path, params=None):
    key = os.environ.get("BALLDONTLIE_API_KEY")
    if not key:
        sys.exit("Set the BALLDONTLIE_API_KEY environment variable first.")
    url = BASE + path + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
    for attempt in range(4):
        pause = 60 / RPM - (time.time() - _last[0])
        if pause > 0:
            time.sleep(pause)
        _last[0] = time.time()
        req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": "prop-lab-updater"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise PermissionError("The API rejected the key, or your plan doesn't include game stats "
                                      "(they need the ALL-STAR plan or the 7-day trial).")
            if e.code == 429 or e.code >= 500:
                time.sleep(15 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Request kept failing: {path}")


def pages(path, params):
    cursor = None
    while True:
        p = dict(params, per_page=100)
        if cursor:
            p["cursor"] = cursor
        d = api(path, p)
        yield from d.get("data", [])
        cursor = (d.get("meta") or {}).get("next_cursor")
        if not cursor:
            return


def norm(s):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())


def find_player(name):
    word = max(name.split(), key=len)
    for p in pages("/players", {"search": word}):
        if norm(p["first_name"] + p["last_name"]) == norm(name):
            return p
    raise LookupError(f"No player named {name!r} was found.")


def minutes(v):
    if v in (None, ""):
        return None
    s = str(v)
    if ":" in s:
        m, sec = s.split(":")[:2]
        return int(m) + (1 if int(sec) >= 30 else 0)
    return int(float(s))


def label(d):
    dt = date.fromisoformat(d)
    return f"{dt:%a} {dt.month}/{dt.day}"


def result(g, team_id):
    home = g["home_team_id"] == team_id
    us, them = (g["home_team_score"], g["visitor_team_score"]) if home else (g["visitor_team_score"], g["home_team_score"])
    ot = max(0, (g.get("period") or 4) - 4)
    tail = "" if ot == 0 else " OT" if ot == 1 else f" {ot}OT"
    return f"{'W' if us > them else 'L'} {us}-{them}{tail}"


def to_game(row, teams):
    """One API stat row -> one Prop Lab game, or None if it shouldn't count."""
    g, t = row["game"], row["team"]
    if (g.get("status_state") or ("final" if g.get("status") == "Final" else "")) != "final":
        return None  # unfinished game
    if g.get("postseason") or g.get("ist_stage") == "Championship":
        return None  # playoffs and the NBA Cup final don't count as regular season
    mins = minutes(row.get("min"))
    if not mins and not (row.get("pts") or row.get("reb") or row.get("ast")):
        return None  # didn't play: excluded, never counted as a miss
    home = g["home_team_id"] == t["id"]
    opp = g["visitor_team_id"] if home else g["home_team_id"]
    game = {"d": label(g["date"]), "o": ("vs " if home else "@ ") + teams.get(opp, "?"), "r": result(g, t["id"]),
            "min": mins, "PTS": row["pts"], "REB": row["reb"], "AST": row["ast"], "TPM": row["fg3m"], "TPA": row.get("fg3a", 0),
            "STL": row["stl"], "BLK": row["blk"], "TO": row["turnover"]}
    return (g["date"], g["id"]), game


# ---------------------------------------------------------------- ESPN (free, unofficial)
ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
ESPN_LOG = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{}/gamelog"
ESPN_SOURCE = "ESPN game-log data (unofficial endpoint, not an official API)"


def espn_get(url):
    for attempt in range(4):
        time.sleep(2)  # be gentle: roughly one request every 2 seconds
        req = urllib.request.Request(url, headers={"User-Agent": "prop-lab-personal-updater (hobby project)",
                                                   "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(20 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"ESPN kept failing: {url}")


def _flat(items):
    for i in items:
        if isinstance(i, dict) and "items" in i:
            yield from _flat(i["items"])
        else:
            yield i


def espn_find(name, cache):
    """Look a player up by name in the 30 team rosters (only runs for names with no id in config.json)."""
    key = norm(name)
    if key not in cache:
        for t in espn_get(ESPN_SITE + "/teams")["sports"][0]["leagues"][0]["teams"]:
            for a in _flat(espn_get(f"{ESPN_SITE}/teams/{t['team']['id']}/roster").get("athletes", [])):
                cache[norm(a.get("fullName") or a.get("displayName") or "")] = int(a["id"])
            if key in cache:
                break
    if key not in cache:
        raise LookupError(f"No player named {name!r} was found on an NBA roster. Add their ESPN id to config.json.")
    return cache[key]


def et_date(stamp):
    """ESPN stamps games in UTC; the US site (and this page) show US Eastern dates."""
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    try:
        from zoneinfo import ZoneInfo
        return dt.astimezone(ZoneInfo("America/New_York")).date()
    except Exception:
        return (dt - timedelta(hours=5)).date()


def in_season(day, season):
    """Return whether an ESPN game date belongs to the configured NBA season."""
    start = date(int(season), 8, 1)
    end = date(int(season) + 1, 8, 1)
    return start <= day < end


def espn_games(pid, season):
    d = espn_get(ESPN_LOG.format(pid))
    labels, events = d.get("labels"), d.get("events")
    if not labels or not isinstance(events, dict):
        raise RuntimeError("ESPN's reply has a different shape than expected; kept the previous data")
    ix = {l: i for i, l in enumerate(labels)}
    missing = [k for k in ("MIN", "3PT", "REB", "AST", "BLK", "STL", "TO", "PTS") if k not in ix]
    if missing:
        raise RuntimeError(f"ESPN's reply is missing columns {missing}; kept the previous data")
    out = {}
    for st in d.get("seasonTypes", []):
        if "regular season" not in (st.get("displayName") or "").lower():
            continue  # preseason, play-in and playoffs don't count
        for cat in st.get("categories", []):
            for ev in cat.get("events", []):
                meta, s = events.get(str(ev.get("eventId"))), ev.get("stats") or []
                if not meta or len(s) < len(labels) or "championship" in (meta.get("eventNote") or "").lower():
                    continue  # the NBA Cup final isn't a regular-season game
                num = lambda k: int(float(s[ix[k]])) if str(s[ix[k]]).replace(".", "", 1).isdigit() else 0
                day = et_date(meta["gameDate"])
                if not in_season(day, season):
                    continue  # ESPN may include prior seasons in its game-log response
                opp = (meta.get("opponent") or {}).get("abbreviation", "?")
                res = f"{meta.get('gameResult', '')} {meta.get('score', '')}".strip()
                three = str(s[ix["3PT"]]).strip()
                three_match = re.match(r"^(\d+)\s*[-/]\s*(\d+)", three)
                tpm = int(three_match.group(1)) if three_match else (int(float(three)) if three.replace(".", "", 1).isdigit() else 0)
                tpa = int(three_match.group(2)) if three_match else None
                out[ev["eventId"]] = ((day.isoformat(), str(ev["eventId"])), {
                    "eid": str(ev["eventId"]),
                    "d": f"{day:%a} {day.month}/{day.day}", "o": f"{meta.get('atVs', 'vs')} {opp}", "r": res,
                    "min": num("MIN"), "PTS": num("PTS"), "REB": num("REB"), "AST": num("AST"),
                    "TPM": tpm, "TPA": tpa, "STL": num("STL"), "BLK": num("BLK"), "TO": num("TO")})
    return sorted(out.values(), key=lambda x: x[0], reverse=True)


def load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def main():
    cfg = json.loads((ROOT / "config.json").read_text())
    source = cfg.get("source", "espn")
    today = date.today()
    season = cfg.get("season") or (today.year if today.month >= 8 else today.year - 1)
    DATA.mkdir(parents=True, exist_ok=True)
    old = {p["id"]: p for p in load(DATA / "players.json", [])}
    ids = load(DATA / "espn_ids.json", {})
    idkey = source + "_id"
    try:
        teams = {t["id"]: ESPN_STYLE.get(t["abbreviation"], t["abbreviation"]) for t in api("/teams")["data"]} \
            if source == "balldontlie" else {}
        out, errors, info = dict(old), [], {}
        for entry in cfg["players"]:
            entry = entry if isinstance(entry, dict) else {"name": entry}
            name = entry["name"]
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            pid = entry.get("id") or old.get(slug, {}).get(idkey)
            try:
                if source == "espn":
                    pid = pid or espn_find(name, ids)
                    games = espn_games(pid, season)
                else:
                    pid = pid or find_player(name)["id"]
                    rows = {}
                    for kind in ("regular", "ist"):  # NBA Cup games are listed under their own type
                        for r in pages("/stats", {"player_ids[]": [pid], "seasons[]": [season], "season_type": kind}):
                            rows[r["game"]["id"]] = r
                    games = sorted((x for x in (to_game(r, teams) for r in rows.values()) if x), key=lambda x: x[0], reverse=True)
                out[slug] = {"id": slug, idkey: pid, "name": name, "season": season,
                             "G": [g for _, g in games], "t": int(time.time() * 1000)}
                info[slug] = {"games": len(games), "last_game": games[0][1]["d"] if games else None}
                print(f"{name}: {len(games)} games")
            except PermissionError:
                raise
            except Exception as e:  # one bad player must not stop the others
                errors.append(f"{name}: {e}")
                print(f"{name}: FAILED - {e}", file=sys.stderr)
                previous = old.get(slug)
                if previous and previous.get("season") == season:
                    out[slug] = previous  # preserve only data explicitly tagged to this season
                else:
                    out[slug] = {"id": slug, idkey: pid, "name": name, "season": season,
                                 "G": [], "t": int(time.time() * 1000)}
    except PermissionError as e:
        sys.exit(f"Stopped without changing any data: {e}")
    wanted = {re.sub(r"[^a-z0-9]+", "-", (p["name"] if isinstance(p, dict) else p).lower()).strip("-") for p in cfg["players"]}
    (DATA / "players.json").write_text(json.dumps([v for k, v in out.items() if k in wanted], separators=(",", ":")))
    if ids:
        (DATA / "espn_ids.json").write_text(json.dumps(ids, indent=0))
    status = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "source": ESPN_SOURCE if source == "espn" else SOURCE, "season": season, "players": info, "errors": errors}
    (DATA / "status.json").write_text(json.dumps(status, indent=1))
    if errors and not info:
        sys.exit(1)


if __name__ == "__main__":
    main()
