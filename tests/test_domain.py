import unittest, tempfile, asyncio
from unittest.mock import patch
from app.cricket import fresh, apply_delivery, bucket, points, MAX_OVERS
from app.db import connect, read_state, balls_after
from app import ai, auth

def d(r=0, extra=None, w=False):
    return {"batRuns":r,"extras":int(extra is not None),"extraType":extra,"wicket":w}

class DomainTest(unittest.TestCase):
    def test_extras_and_run_rate(self):
        s=fresh()
        s,b=apply_delivery(s,d(4),1)
        self.assertEqual((s["runs"],s["legalBalls"],s["runRate"]),(4,1,24))
        s,b=apply_delivery(s,d(extra="wide"),2)
        self.assertEqual((s["runs"],s["overs"],s["extras"]),(5,"0.1",1))
        self.assertFalse(b["legal"])
        s,b=apply_delivery(s,d(extra="no-ball"),3)
        s,b=apply_delivery(s,d(w=True),4)
        self.assertFalse(b["wicket"]) # free hit
        self.assertEqual(s["legalBalls"],2)
    def test_over_end(self):
        s=fresh()
        for i in range(1,7):s,b=apply_delivery(s,d(1),i)
        self.assertTrue(b["overEnded"]); self.assertEqual(b["overRuns"],6)
        self.assertEqual(s["overs"],"1.0");self.assertFalse(s["overStarted"])
        self.assertEqual(s["overRuns"],0)
    def test_innings_and_cycle(self):
        s=fresh()
        for i in range(36):s,b=apply_delivery(s,d(1),i+1)
        self.assertTrue(s["completed"])
        s,b=apply_delivery(s,d(6),37)
        self.assertEqual((s["innings"],s["target"],s["cycle"]),(2,37,1))
        for i in range(6):s,b=apply_delivery(s,d(6),38+i)
        self.assertTrue(s["completed"])
        s,b=apply_delivery(s,d(),44)
        self.assertEqual((s["cycle"],s["innings"],b["seq"]),(2,1,44))
    def test_bucket_scores(self):
        self.assertEqual([bucket(x) for x in (0,5,6,10,11)],["0-5","0-5","6-10","6-10","11+"])
        self.assertEqual(points("0-5","0-5"),10)
        self.assertEqual(points("0-5","6-10"),3)
        self.assertEqual(points("11+","0-5"),0)
    def test_auth(self):
        pwd=auth.hash_password("excellent-password")
        self.assertTrue(auth.verify_password("excellent-password",pwd))
        self.assertFalse(auth.verify_password("incorrect",pwd))
        token=auth.token_for(12,b"test-secret")
        self.assertEqual(auth.token_user(token,b"test-secret"),12)
        self.assertIsNone(auth.token_user(token+"x",b"test-secret"))
    def test_grounding(self):
        s,b=apply_delivery(fresh(),d(4),1)
        async def run():
            self.assertIn("4 runs",await ai.ask("Who is the top scorer?",s,None))
            self.assertIn("not available",await ai.ask("Who won yesterday?",s,None))
            self.assertFalse(await ai.moderate("You are an idiot"))
            with patch("app.ai.llm",return_value="1000 invented runs"):
                line,status=await ai.commentary(b)
                self.assertEqual(status,"fallback")
                self.assertNotIn("1000",line)
            with patch("app.ai.llm",return_value="1"):
                line,status=await ai.commentary(b)
                self.assertEqual(status,"ai")
                self.assertIn("four",line)
            with patch("app.ai.llm",return_value="0,3,4"):
                highlights,status=await ai.innings_summary(s)
                self.assertEqual((len(highlights),status),(3,"ai"))
        asyncio.run(run())
