#!/usr/bin/env python3
"""Build opponent defensive averages from ESPN game boxscores.

Full game summaries provide complete team boxscores, including 3PA and 3PM.
Summaries are cached locally so the daily workflow fetches only new games.
Player game logs remain a fallback when an event summary is unavailable.
"""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "data"
CACHE = ROOT / "cache" / "espn_boxscores.json"
ESPN_SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"
ALIASES = {
    "UTA": "UTAH", "NYK": "NY", "GSW": "GS", "SAS": "SA",
    "NOP": "NO", "WAS": "WSH", "PHO": "PHX", "BRK": "BKN",
    "CHO": "CHA",
}
METRICS = ("PTS", "REB", "AST", "TPM", "TPA", "STL", "BLK", "TO")


def team_code(value):
    code = str(value or "").strip().upper()
    return ALIASES.get(code, code)


def opponent_code(value):
    match = re.search(r"(?:VS\.?|@)\s*([A-Z]{2,4})", str(value or "").upper())
    return team_code(match.group(1)) if match else None


def number(value):
    match = re.search(r"-?\d+(?:\.\d+)?", str(value or ""))
    return float(match.group()) if match else 0.0


def minutes(value):
    value = str(value or "").strip()
    if ":" in value:
        parts = value.split(":")
        try:
            return float(parts[0]) + float(parts[1]) / 60
        except (ValueError, IndexError):
            return 0.0
    return number(value)


def made_attempted(value):
    match = re.search(r"(\d+)\s*[-/]\s*(\d+)", str(value or ""))
    return (int(match.group(1)), int(match.group(2))) if match else (None, None)


def parse_summary(summary):
    """Return {TEAM: {metrics..., players}} from an ESPN summary response."""
    boxscore = (summary or {}).get("boxscore") or {}
    totals = {}
    for team_group in boxscore.get("players") or []:
        team = team_group.get("team") or {}
        code = team_code(team.get("abbreviation") or team.get("shortDisplayName"))
        if not code:
            continue
        row = {"players": 0, "tpa_players": 0, **{key: 0 for key in METRICS}}
        for stat_group in team_group.get("statistics") or []:
            names = stat_group.get("names") or []
            for athlete in stat_group.get("athletes") or []:
                values = athlete.get("stats") or []
                stats = dict(zip(names, values))
                if minutes(stats.get("MIN")) <= 0:
                    continue
                row["players"] += 1
                for key, source in (("PTS", "PTS"), ("REB", "REB"), ("AST", "AST"),
                                    ("STL", "STL"), ("BLK", "BLK"), ("TO", "TO")):
                    row[key] += number(stats.get(source))
                made, attempted = made_attempted(stats.get("3PT"))
                if made is not None:
                    row["TPM"] += made
                    row["TPA"] += attempted
                    row["tpa_players"] += 1
                else:
                    # Some ESPN responses expose makes separately without attempts.
                    row["TPM"] += number(stats.get("3PM"))
        row["tpa_available"] = row["players"] > 0 and row["tpa_players"] == row["players"]
        if row["players"]:
            totals[code] = row
    return totals


def fetch_summary(event_id):
    url = ESPN_SUMMARY + "?" + urllib.parse.urlencode({"event": event_id})
    request = urllib.request.Request(
        url, headers={"User-Agent": "Prop-Lab-personal-analytics", "Accept": "application/json"})
    for attempt in range(4):
        if attempt == 0:
            time.sleep(1.0)  # keep requests gentle; summaries are cached after the first fetch
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(5 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError):
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("ESPN summary request failed after retries")


def sync_boxscore_cache(players, cache_path=CACHE):
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    event_ids = sorted({str(game.get("eid") or game.get("eventId"))
                        for player in players for game in player.get("G", [])
                        if game.get("eid") or game.get("eventId")})
    missing = [event_id for event_id in event_ids if event_id not in cache]
    failed = []
    def save_cache():
        cache_path.write_text(json.dumps(cache, separators=(",", ":")) + "\n", encoding="utf-8")
    for index, event_id in enumerate(missing, 1):
        try:
            teams = parse_summary(fetch_summary(event_id))
            if len(teams) < 2:
                raise RuntimeError("summary did not contain both team boxscores")
            cache[event_id] = {
                "teams": teams,
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
            print(f"Boxscore {index}/{len(missing)}: {event_id} ({len(teams)} teams)")
        except Exception as exc:
            failed.append(f"{event_id}: {exc}")
            print(f"Boxscore {event_id} unavailable: {exc}")
        if index % 20 == 0 or index == len(missing):
            save_cache()
    if missing and not cache_path.exists():
        save_cache()
    # Drop prior-season events so the persistent cache stays scoped to this season.
    cache = {event_id: cache[event_id] for event_id in event_ids if event_id in cache}
    save_cache()
    return cache, failed


def position_group(value):
    """Normalize ESPN roster positions into broad G/F/C buckets."""
    position = str(value or "").upper()
    if "C" in position or "CENTER" in position:
        return "C"
    if "F" in position or "FORWARD" in position:
        return "F"
    if "G" in position or "GUARD" in position:
        return "G"
    return None


def build_position_defense(players, roster):
    """Build position splits from tracked player logs, exposing sample coverage."""
    positions = {
        str(player.get("espn_id") or player.get("id")): position_group(player.get("position"))
        for player in roster
    }
    by_game = defaultdict(lambda: {"players": 0, **{key: 0 for key in METRICS}})
    for player in players:
        player_id = str(player.get("espn_id") or player.get("id") or "")
        group = positions.get(player_id)
        if not group:
            continue
        for game in player.get("G", []):
            event_id = str(game.get("eid") or game.get("eventId") or game.get("d") or "")
            opponent = opponent_code(game.get("o"))
            if not event_id or not opponent or not number(game.get("min")):
                continue
            row = by_game[(opponent, group, event_id)]
            row["players"] += 1
            for metric in METRICS:
                value = game.get(metric)
                if isinstance(value, (int, float)):
                    row[metric] += value

    grouped = defaultdict(list)
    for (opponent, group, _event_id), row in by_game.items():
        if row["players"] >= 2:
            grouped[(opponent, group)].append(row)

    result = defaultdict(dict)
    for (opponent, group), rows in grouped.items():
        if len(rows) < 5:
            continue
        item = {
            "games": len(rows),
            "tracked_players_per_game": round(sum(row["players"] for row in rows) / len(rows), 1),
        }
        for metric in METRICS:
            item[metric] = round(sum(row[metric] for row in rows) / len(rows), 2)
        result[opponent][group] = item
    return dict(result)


def build(players, boxscores=None, roster=None):
    """Aggregate full boxscores, with tracked-player logs filling missing games."""
    boxscores = boxscores or {}
    # The persistent cache may contain boxscores from older seasons. Only use
    # events still present in the current-season player logs.
    current_event_ids = {
        str(game.get("eid") or game.get("eventId"))
        for player in players for game in player.get("G", [])
        if game.get("eid") or game.get("eventId")
    }
    # Recover event dates from player logs; ESPN event IDs are not chronological.
    event_dates = {}
    now = datetime.now(timezone.utc)
    for player in players:
        for game in player.get("G", []):
            event_id = str(game.get("eid") or game.get("eventId") or "")
            match = re.search(r"(\\d{1,2})/(\\d{1,2})", str(game.get("d", "")))
            if event_id and match:
                month, day = int(match.group(1)), int(match.group(2))
                year = now.year - (1 if month > now.month + 6 else 0)
                try:
                    event_dates[event_id] = datetime(year, month, day).date().isoformat()
                except ValueError:
                    pass

    # One allowed-stat row per team per game. Cache entries are keyed by ESPN event id.
    game_rows = defaultdict(list)
    full_event_ids = set()
    for event_id, entry in boxscores.items():
        if str(event_id) not in current_event_ids:
            continue
        teams = (entry or {}).get("teams") or {}
        codes = list(teams)
        if len(codes) < 2 or any(int(teams[code].get("players") or 0) < 6 for code in codes):
            continue
        full_event_ids.add(str(event_id))
        for defending_team in codes:
            for opponent in codes:
                if defending_team == opponent:
                    continue
                allowed = teams[opponent]
                game_rows[team_code(defending_team)].append({
                    "event_date": event_dates.get(str(event_id), ""),
                    "players": int(allowed.get("players") or 0),
                    "tpa_available": bool(allowed.get("tpa_available", "TPA" in allowed)),
                    **{key: number(allowed.get(key)) for key in METRICS},
                })

    # Fallback rows are used only when a full ESPN summary is not cached.
    fallback = defaultdict(lambda: {"players": 0, "tpa_players": 0, **{key: 0 for key in METRICS}})
    for player in players:
        for game in player.get("G", []):
            event_id = str(game.get("eid") or game.get("eventId") or "")
            if event_id and event_id in full_event_ids:
                continue
            opponent = opponent_code(game.get("o"))
            date_match = re.search(r"\d{1,2}/\d{1,2}", str(game.get("d", "")))
            if not opponent or not date_match or not number(game.get("min")):
                continue
            key = (event_id or date_match.group(0), opponent)
            row = fallback[key]
            row["event_date"] = event_dates.get(event_id, "")
            row["players"] += 1
            for metric in METRICS:
                value = game.get(metric)
                if isinstance(value, (int, float)):
                    row[metric] += value
            if isinstance(game.get("TPA"), (int, float)):
                row["tpa_players"] += 1
    for (_, opponent), row in fallback.items():
        row["tpa_available"] = row["players"] > 0 and row["tpa_players"] == row["players"]
        if row["players"] >= 6:
            game_rows[opponent].append(row)

    teams = {}
    for team, rows in sorted(game_rows.items()):
        rows = [row for row in rows if row.get("players", 0) >= 6]
        if not rows:
            continue
        rows = sorted(rows, key=lambda row: row.get("event_date", ""), reverse=True)
        recent_rows = rows[:10]
        item = {
            "games": len(rows),
            "coverage_players_per_game": round(sum(r["players"] for r in rows) / len(rows), 1),
            "recent_games": len(recent_rows),
            "recent_10": {},
        }
        for metric in METRICS:
            if metric == "TPA":
                available = [r for r in rows if r.get("tpa_available")]
                item[metric] = round(sum(r[metric] for r in available) / len(available), 2) if len(available) == len(rows) and available else None
            else:
                item[metric] = round(sum(r[metric] for r in rows) / len(rows), 2)
            recent_values = [r[metric] for r in recent_rows if metric != "TPA" or r.get("tpa_available")]
            item["recent_10"][metric] = (
                round(sum(recent_values) / len(recent_values), 2)
                if recent_values and (metric != "TPA" or len(recent_values) == len(recent_rows))
                else None
            )
        teams[team] = item

    league = {}
    for metric in METRICS:
        values = [item[metric] for item in teams.values()
                  if item["games"] and isinstance(item.get(metric), (int, float))]
        league[metric] = round(sum(values) / len(values), 2) if values else None

    recent_league = {}
    for metric in METRICS:
        values = [item["recent_10"][metric] for item in teams.values()
                  if item["recent_games"] and isinstance(item["recent_10"].get(metric), (int, float))]
        recent_league[metric] = round(sum(values) / len(values), 2) if values else None

    position_defense = build_position_defense(players, roster or [])
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "ESPN full game boxscores with tracked-player log fallback",
        "teams": teams,
        "league_average": league,
        "recent_league_average": recent_league,
        "position_defense": position_defense,
        "boxscore_games": len(full_event_ids),
        "player_log_fallback_games": sum(1 for row in fallback.values() if row["players"] >= 6),
        "three_point_attempts_available": any(
            isinstance(item.get("TPA"), (int, float)) for item in teams.values()),
    }


def main():
    players = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    roster = json.loads((DATA / "league_players.json").read_text(encoding="utf-8"))
    cache, failures = sync_boxscore_cache(players)
    output = build(players, cache, roster)
    output["boxscore_fetch_errors"] = len(failures)
    (DATA / "opponent_defense.json").write_text(
        json.dumps(output, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote opponent defense for {len(output['teams'])} teams; "
          f"{output['boxscore_games']} full boxscores, "
          f"{output['player_log_fallback_games']} fallback games, "
          f"3PA available={output['three_point_attempts_available']}.")


if __name__ == "__main__":
    main()
