import unittest
from datetime import timedelta
from unittest.mock import Mock,patch
from fastapi import HTTPException
from app.controls import advance, Command, change, now
from app.cricket import fresh

class MatchControlTests(unittest.TestCase):
    @patch("app.controls.random_delivery",return_value=dict(batRuns=1,extras=0,extraType=None,wicket=False))
    def test_pause_and_resume(self,_):
        db=Mock()
        s=fresh()
        change(db,s,Command(action="pause",cycle=1,message="Tea break",targetOver=2,innings=1,seconds=30))
        for i in range(12):
            s,b=advance(db,s,i+1)
        self.assertEqual(s["legalBalls"],12)
        self.assertIsNone(advance(db,s,13))
        with patch("app.controls.now",return_value=now()+timedelta(seconds=31)):
            s,b=advance(db,s,13)
        self.assertNotIn("pause",s)
        self.assertEqual(s["notice"],"Play resumed")
        self.assertEqual(b["seq"],13)

    def test_schedule_end_and_wait(self):
        db=Mock()
        s=fresh()
        change(db,s,Command(action="schedule",cycle=2,teams=["WI","SA"],start=now()+timedelta(minutes=1)))
        change(db,s,Command(action="end",cycle=1))
        import copy
        self.assertIsNone(advance(db,copy.deepcopy(s),2))
        with patch("app.controls.now",return_value=now()+timedelta(minutes=2)):
            s,b=advance(db,s,2)
        self.assertEqual((s["cycle"],s["battingTeam"],s["bowlingTeam"]),(2,"WI","SA"))
        self.assertNotIn("ended",s)
        with self.assertRaises(HTTPException):
            change(db,s,Command(action="end",cycle=1))
