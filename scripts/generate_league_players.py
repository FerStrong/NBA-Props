import concurrent.futures
import json
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
WEB = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba"


def get(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "NBA-Props-dashboard", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.load(response)


data = get(BASE + "/teams")
entries = data.get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", [])
teams = [entry.get("team", {}) for entry in entries if entry.get("team", {}).get("id")]
if len(teams) < 25:
    raise RuntimeError(f"ESPN returned only {len(teams)} NBA teams.")


def roster_for(team):
    roster = get(BASE + "/teams/" + str(team["id"]) + "/roster")
    found = {}

    def walk(items, inherited_position=""):
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if isinstance(item.get("items"), list):
                walk(item["items"], item.get("position") or item.get("name") or inherited_position)
            elif item.get("id"):
                position = item.get("position") or {}
                color = str(team.get("color") or "").replace("#", "")
                found[str(item["id"])] = {
                    "espn_id": str(item["id"]),
                    "name": item.get("fullName") or item.get("displayName") or item.get("shortName") or "Unknown player",
                    "teamAbbr": str(team.get("abbreviation") or "").upper(),
                    "teamName": team.get("displayName") or team.get("name") or team.get("abbreviation") or "Unknown team",
                    "position": (
                        position.get("abbreviation") or position.get("displayName") or position.get("name") or inherited_position
                    ) if isinstance(position, dict) else str(position),
                    "teamColor": color if len(color) == 6 and all(c in "0123456789abcdefABCDEF" for c in color) else "",
                    "logo": (team.get("logos") or [{}])[0].get("href", ""),
                    "jersey": item.get("jersey", ""),
                    "ppg": None,
                    "rank": None,
                }
    walk(roster.get("athletes", []))
    return found


found = {}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    for roster in pool.map(roster_for, teams):
        found.update(roster)
if len(found) < 300:
    raise RuntimeError(f"ESPN returned only {len(found)} roster players; refusing to publish an incomplete league directory.")

# Let ESPN choose the active season. Hard-coding the calendar-year season can
# point at a season identifier with no regular-season leaderboard yet.
ppg_values = {}
page = 1
sample_shape = None
while True:
    params = urllib.parse.urlencode({
        "category": "offensive",
        "sort": "offensive.avgPoints:desc",
        "limit": 500,
        "page": page,
        "seasontype": 2,
    })
    leaders = get(WEB + "/statistics/byathlete?" + params)
    athletes = leaders.get("athletes") or []
    if sample_shape is None:
        sample_shape = {
            "top_level_keys": list(leaders.keys()),
            "athlete_count": len(athletes),
            "first_entry_keys": list(athletes[0].keys()) if athletes else [],
            "top_level_categories": leaders.get("categories"),
            "first_entry_categories": (athletes[0].get("categories") if athletes else None),
            "first_entry_sample": athletes[0] if athletes else None,
        }

    category_definitions = {
        category.get("name"): category
        for category in (leaders.get("categories") or [])
        if isinstance(category, dict)
    }

    def find_points_per_game(entry):
        # ESPN puts stat names in the top-level category definitions, while
        # each athlete's category contains only aligned values/totals arrays.
        athlete_categories = {
            category.get("name"): category
            for category in (entry.get("categories") or [])
            if isinstance(category, dict)
        }
        definition = category_definitions.get("offensive") or {}
        athlete_offense = athlete_categories.get("offensive") or {}
        names = definition.get("names") or []
        values = athlete_offense.get("values") or []
        totals = athlete_offense.get("totals") or []
        try:
            index = names.index("avgPoints")
        except ValueError:
            return None
        for source in (values, totals):
            if index < len(source) and source[index] not in (None, ""):
                try:
                    return float(str(source[index]).replace(",", ""))
                except (TypeError, ValueError):
                    continue
        return None

    for entry in athletes:
        athlete = entry.get("athlete") or {}
        pid = str(athlete.get("id") or "")
        ppg = find_points_per_game(entry)
        if pid and ppg is not None:
            ppg_values[pid] = ppg

    pagination = leaders.get("pagination") or {}
    pages = int(pagination.get("pages") or 1)
    if page >= pages or not athletes:
        break
    page += 1

if len(ppg_values) < 100:
    raise RuntimeError(
        "ESPN returned only "
        + str(len(ppg_values))
        + " scoring averages. Leaderboard response sample: "
        + json.dumps(sample_shape, separators=(",", ":"))[:5000]
    )

league_players = []
for pid, player in found.items():
    player["ppg"] = ppg_values.get(pid)
    league_players.append(player)

league_players.sort(key=lambda player: (
    player["ppg"] is None,
    -(player["ppg"] or 0),
    player["name"].lower(),
))
ranked = [player for player in league_players if player["ppg"] is not None]
for index, player in enumerate(ranked, 1):
    player["rank"] = index

Path("site/data/league_players.json").write_text(
    json.dumps(league_players, separators=(",", ":")), encoding="utf-8"
)
Path("site/data/player_metadata.json").write_text(
    json.dumps({
        player["espn_id"]: {
            key: player[key]
            for key in ("teamAbbr", "teamName", "position", "teamColor", "logo")
        }
        for player in league_players
    }, separators=(",", ":")),
    encoding="utf-8",
)
print(
    f"Saved {len(league_players)} current NBA roster players across {len(teams)} teams; "
    f"{len(ppg_values)} have season PPG values."
)
