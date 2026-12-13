import unittest
from scripts.build_matchup_data import build, opponent_code


class MatchupDataTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
