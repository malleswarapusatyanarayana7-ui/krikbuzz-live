import unittest
from app.cricket import SERIES, CLUBS, fresh, fixture, next_innings, teams_for, apply_delivery


class FixtureTests(unittest.TestCase):
    def test_rotation(self):
        self.assertEqual(len(set(SERIES)), 12)
        self.assertEqual(fixture(13), fixture(1))
        for cycle, pair in enumerate(SERIES, 1):
            state = fresh(cycle)
            for innings in (1, 2):
                self.assertEqual(tuple(t["code"] for t in teams_for(state)), pair)
                self.assertEqual(state["innings"], innings)
                while not state["completed"]:
                    state, ball = apply_delivery(state, dict(batRuns=1, extras=0, extraType=None, wicket=False), 1)
                    self.assertIn(ball["batter"], CLUBS[pair[innings-1]]["players"])
                    self.assertIn(ball["bowler"], CLUBS[pair[2-innings]]["players"])
                state = next_innings(state)
            self.assertEqual(state["cycle"], cycle+1)

    def test_existing_game_keeps_original_sides(self):
        old = fresh(2, pair=("IND","AUS"))
        chase = next_innings(old)
        self.assertEqual([t["code"] for t in teams_for(chase)], ["IND","AUS"])
        self.assertEqual(next_innings(chase)["battingTeam"], fixture(3)[0])
