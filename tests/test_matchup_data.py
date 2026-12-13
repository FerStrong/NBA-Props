import unittest
from datetime import date
from scripts.build_matchup_data import build, opponent_code, parse_summary
from update_stats import in_season


class MatchupDataTests(unittest.TestCase):
    def test_configured_season_window_excludes_previous_season_games(self):
        self.assertFalse(in_season(date(2026, 4, 12), 2026))
        self.assertTrue(in_season(date(2026, 10, 21), 2026))
        self.assertTrue(in_season(date(2027, 4, 17), 2026))
        self.assertFalse(in_season(date(2027, 8, 1), 2026))

    def test_team_aliases(self):
        self.assertEqual(opponent_code("@ NYK"), "NY")
        self.assertEqual(opponent_code("vs. GSW"), "GS")
        self.assertEqual(opponent_code("@ MIL"), "MIL")

    def test_aggregates_allowed_stats_and_coverage(self):
        players = []
        for i in range(6):
            players.append({"G": [{"d": "Mon 12/1", "o": "@ BOS", "min": 20,
                                   "PTS": 10, "REB": 4, "AST": 2, "TPM": 2,
                                   "TPA": 5, "STL": 1, "BLK": 0, "TO": 1}]})
        result = build(players)
        bos = result["teams"]["BOS"]
        self.assertEqual(bos["games"], 1)
        self.assertEqual(bos["PTS"], 60)
        self.assertEqual(bos["TPM"], 12)
        self.assertEqual(bos["TPA"], 30)
        self.assertEqual(bos["coverage_players_per_game"], 6)

    def test_low_coverage_game_is_not_ranked(self):
        players = [{"G": [{"d": "Mon 12/1", "o": "vs BOS", "min": 20, "PTS": 10}]}
                   for _ in range(5)]
        self.assertNotIn("BOS", build(players)["teams"])

    def test_missing_attempts_are_not_treated_as_zero(self):
        players = []
        for index in range(6):
            game = {"d": "Mon 12/1", "o": "@ BOS", "min": 20, "PTS": 10, "TPM": 1}
            game["TPA"] = 3 if index < 5 else None
            players.append({"G": [game]})
        result = build(players)
        self.assertIsNone(result["teams"]["BOS"]["TPA"])
        self.assertIsNone(result["league_average"]["TPA"])
        self.assertFalse(result["three_point_attempts_available"])

    def test_parse_full_espn_boxscore_includes_three_point_attempts(self):
        summary = {"boxscore": {"players": [
            {"team": {"abbreviation": "BOS"}, "statistics": [{
                "names": ["MIN", "3PT", "PTS", "REB", "AST", "STL", "BLK", "TO"],
                "athletes": [
                    {"stats": ["32:10", "4-9", "22", "5", "4", "1", "0", "2"]},
                    {"stats": ["18:00", "2-4", "11", "3", "1", "0", "1", "0"]},
                    {"stats": ["DNP", "0-0", "0", "0", "0", "0", "0", "0"]},
                ],
            }]},
            {"team": {"abbreviation": "NYK"}, "statistics": [{
                "names": ["MIN", "3PT", "PTS", "REB", "AST", "STL", "BLK", "TO"],
                "athletes": [
                    {"stats": ["35:00", "3-8", "19", "7", "6", "2", "1", "3"]},
                    {"stats": ["20:00", "1-3", "8", "2", "2", "0", "0", "1"]},
                ],
            }]},
        ]}}
        teams = parse_summary(summary)
        self.assertEqual(teams["BOS"]["TPM"], 6)
        self.assertEqual(teams["BOS"]["TPA"], 13)
        self.assertEqual(teams["BOS"]["players"], 2)
        self.assertEqual(teams["NY"]["TPM"], 4)

    def test_full_boxscores_drive_allowed_stats_and_three_point_ranks(self):
        boxscores = {"event-1": {"teams": {
            "BOS": {"players": 10, "PTS": 110, "REB": 45, "AST": 25, "TPM": 12, "TPA": 32, "STL": 7, "BLK": 4, "TO": 13},
            "NY": {"players": 10, "PTS": 120, "REB": 48, "AST": 29, "TPM": 16, "TPA": 42, "STL": 8, "BLK": 5, "TO": 15},
        }}}
        players = [{"G": [{"eid": "event-1"}]}]
        result = build(players, boxscores)

    def test_cached_boxscores_from_other_seasons_are_ignored(self):
        def teams(bos_pts, ny_pts):
            return {
                "BOS": {"players": 10, "PTS": bos_pts, "REB": 45, "AST": 25, "TPM": 12, "TPA": 32, "STL": 7, "BLK": 4, "TO": 13},
                "NY": {"players": 10, "PTS": ny_pts, "REB": 48, "AST": 29, "TPM": 16, "TPA": 42, "STL": 8, "BLK": 5, "TO": 15},
            }
        players = [{"G": [{"eid": "current-game"}]}]
        boxscores = {
            "current-game": {"teams": teams(110, 120)},
            "old-season-game": {"teams": teams(300, 400)},
        }
        result = build(players, boxscores)
        self.assertEqual(result["boxscore_games"], 1)
        self.assertEqual(result["teams"]["BOS"]["PTS"], 120)
        self.assertEqual(result["teams"]["BOS"]["PTS"], 120)
        self.assertEqual(result["teams"]["BOS"]["TPM"], 16)
        self.assertEqual(result["teams"]["BOS"]["TPA"], 42)
        self.assertTrue(result["three_point_attempts_available"])
        self.assertEqual(result["boxscore_games"], 1)


if __name__ == "__main__":
    unittest.main()
