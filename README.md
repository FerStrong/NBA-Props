# Prop Lab (auto-updating, free)

Every morning this project pulls fresh NBA game logs for the players in `config.json`, saves them in your repo, and
republishes the Prop Lab page. You never paste anything, and it costs nothing.

## One-time setup (about 10 minutes, no key needed)

1. **Make a GitHub repository** (free account) and upload everything in this folder, including the hidden
   `.github` folder.
2. **Turn on the website.** Settings > Pages > Source: **GitHub Actions**. (Pages on a free account needs a public
   repo. Only stats are public.)
3. **Run it once.** Actions tab > "Update stats and publish site" > Run workflow. When it's green, your site link is in
   Settings > Pages. After that it runs by itself every day at 10:30 UTC.
4. **Check it.** Open the page, load one player, and compare their newest game with ESPN's game log page. This
   matters because the data comes from an unofficial source (see below).

## Everyday use

- **Add or remove players:** edit the names in `config.json`. A name is enough for current NBA players; if a name
  isn't found, add the number from the player's ESPN link (espn.com/nba/player/_/id/**3975**/stephen-curry).
- The page shows the source and the last successful update time. If an update fails, it keeps the last good data and says so.
- Playoffs, preseason and the NBA Cup final are left out. Games a player missed are skipped, never counted as misses.

## Be aware: the free source is unofficial

ESPN has no official public data service. This uses the same hidden endpoint ESPN's own website uses. That means
ESPN can change or block it at any time, and ESPN's terms may not allow automated use. It's one request every couple of
seconds, once a day, for a handful of players. Please keep it that small and personal; don't share the data service
or run it more often. If it ever stops working, the page keeps showing the last good data, and you can paste a log by hand or ask
Claude to refresh your players.

## Optional paid source

BALLDONTLIE is an official data service (about $9.99/month for game stats). To use it, set `"source": "balldontlie"` in
`config.json` and add your key as a repo secret named `BALLDONTLIE_API_KEY`. Never put a key in a file.

## Matchup advantage and daily report

- The daily updater builds opponent allowed-per-game averages from ESPN full-game boxscores, including both 3-point attempts (3PA) and makes (3PM). Boxscores are cached in the repository, so later updates only need to fetch new games. Tracked player logs fill in when a full summary is unavailable. Matchup ranks include sample coverage and should be treated as context, not certainty.
- Save a projection before the game to add it to the daily performance report. Once the player's next game appears in the refreshed logs, the report grades it as a hit, miss, push, or void. You can also enter an actual result manually. The report breaks accuracy down by stat, confidence, player, and matchup advantage.
- Saved predictions live in this browser's local storage. Use Export report data and Import report data to back up or move the history; it does not automatically sync across browsers or devices.

The free ESPN source remains unofficial and may change; matchup data is an estimate from tracked players' box scores, not an official team-defense feed.
Test locally: `python update_stats.py`, then `python -m http.server -d site` and open the page.
