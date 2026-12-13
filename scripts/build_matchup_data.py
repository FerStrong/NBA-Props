#!/usr/bin/env python3
"""Build opponent defensive averages from the saved ESPN player game logs.

Each player's box score is treated as production allowed by the opponent they faced.
Because the free roster feed may not contain every player in every game, the output
records player-row coverage and only ranks team-games with at least six logged players.
"""
import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "site" / "data"
ALIASES = {
    "UTA": "UTAH", "NYK": "NY", "GSW": "GS", "SAS": "SA",
    "NOP": "NO", "WAS": "WSH", "PHO": "PHX", "BRK": "BKN",
    "CHO": "CHA",
}
METRICS = ("PTS", "REB", "AST", "TPM", "TPA", "STL", "BLK", "TO")


def opponent_code(value):
    match = re.search(r"(?:vs\\.?|@)\\s*([A-Z]{2,4})", str(value or "").upper())
    if not match:
        return None
    code = match.group(1)
    return ALIASES.get(code, code)


def build(players):
    games = defaultdict(lambda: {"players": 0, **{key: 0 for key in METRICS}})
    for player in players:
        for game in player.get("G", []):
            opponent = opponent_code(game.get("o"))
            date_match = re.search(r"\\d{1,2}/\\d{1,2}", str(game.get("d", "")))
            if not opponent or not date_match:
                continue
            # Do not count DNP/zero-minute rows as defensive production.
            if not game.get("min"):
                continue
            key = (opponent, date_match.group(0))
            row = games[key]
            row["players"] += 1
            for metric in METRICS:
                value = game.get(metric)
                if isinstance(value, (int, float)):
                    row[metric] += value

    by_team = defaultdict(list)
    for (team, game_date), totals in games.items():
        if totals["players"] < 6:
            continue
        by_team[team].append({"date": game_date, **totals})

    teams = {}
    for team, rows in sorted(by_team.items()):
        item = {"games": len(rows), "coverage_players_per_game": round(
            sum(r["players"] for r in rows) / len(rows), 1)}
        for metric in METRICS:
            item[metric] = round(sum(r[metric] for r in rows) / len(rows), 2)
        teams[team] = item

    league = {}
    for metric in METRICS:
        values = [item[metric] for item in teams.values() if item["games"]]
        league[metric] = round(sum(values) / len(values), 2) if values else None

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Aggregated player box scores from saved ESPN game logs",
        "minimum_logged_players_per_team_game": 6,
        "teams": teams,
        "league_average": league,
    }


def main():
    players = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    output = build(players)
    (DATA / "opponent_defense.json").write_text(
        json.dumps(output, separators=(",", ":")) + "\\n", encoding="utf-8")
    print(f"Wrote opponent defense for {len(output['teams'])} teams.")


if __name__ == "__main__":
    main()
