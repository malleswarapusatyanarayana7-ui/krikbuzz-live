"""End-to-end HTTP and 50 independent real WebSocket clients against a subprocess.
Run: python -m unittest discover -s tests -v
"""
import asyncio, json, os, socket, subprocess, sys, tempfile, time, unittest
from pathlib import Path
import httpx, psycopg2, uuid
from app.config import DATABASE_URL
import websockets
from app.cricket import bucket, points

ROOT=Path(__file__).resolve().parents[1]

class ContractTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema="test_"+uuid.uuid4().hex
        cls.conn=psycopg2.connect(DATABASE_URL)
        cls.conn.autocommit=True
        cls.conn.cursor().execute("CREATE SCHEMA "+cls.schema)
        with socket.socket() as s:s.bind(("127.0.0.1",0));cls.port=s.getsockname()[1]
        cls.base=f"http://127.0.0.1:{cls.port}"
        cls.ws=f"ws://127.0.0.1:{cls.port}/ws?matchId=demo"
        env={**os.environ,"PGOPTIONS":"-c search_path="+cls.schema,"BUS_PREFIX":cls.schema,"BALL_INTERVAL":"2.5","PORT":str(cls.port),
             "LLM_API_KEY":"","ADMIN_EMAIL":"admin@example.com","ADMIN_PASSWORD":"secret-admin-123"}
        with socket.socket() as s:s.bind(("127.0.0.1",0));cls.second=s.getsockname()[1]
        cls.other=subprocess.Popen([sys.executable,"run.py"],cwd=ROOT,env={**env,"PORT":str(cls.second)},stdout=subprocess.DEVNULL)
        cls.proc=subprocess.Popen([sys.executable,"run.py"],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=None)
        for _ in range(80):
            try:
                if all(httpx.get(f"http://127.0.0.1:{port}/api/health",timeout=0.3,trust_env=False).status_code==200 for port in (cls.port,cls.second)):return
            except httpx.HTTPError:pass
            time.sleep(.1)
        raise RuntimeError("Server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.other.terminate();cls.other.wait(timeout=8)
        cls.proc.terminate()
        try:cls.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:cls.proc.kill()
        cls.conn.cursor().execute("DROP SCHEMA "+cls.schema+" CASCADE")
        cls.conn.close()

    async def test_full_contract(self):
        async with httpx.AsyncClient(base_url=self.base,timeout=10,trust_env=False) as c:
            self.assertEqual((await c.get("/api/health")).json(),{"status":"ok"})
            r=await c.post("/api/auth/signup",json={"email":"fan@example.com","password":"password123","name":"Fan","role":"admin"})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()["user"]["role"],"fan")
            token=r.json()["token"];fan={"Authorization":"Bearer "+token}
            login=await c.post("/api/auth/login",json={"email":"fan@example.com","password":"password123"})
            self.assertEqual(login.status_code,200)
            self.assertEqual((await c.post("/api/auth/login",json={"email":"fan@example.com","password":"wrong"})).status_code,401)
            self.assertEqual((await c.post("/api/matches/demo/simulate",headers=fan)).status_code,403)
            self.assertEqual((await c.post("/api/matches/demo/simulate")).status_code,401)
            adm=(await c.post("/api/auth/login",json={"email":"admin@example.com","password":"secret-admin-123"})).json()
            admin={"Authorization":"Bearer "+adm["token"]};self.assertEqual(adm["user"]["role"],"admin")
            m=(await c.get("/api/matches")).json()["matches"][0];self.assertEqual(m["id"],"demo")
            w=m["predictionWindow"]
            p={**w,"bucket":"6-10"}
            r=await c.post("/api/matches/demo/predictions",headers=fan,json=p)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual((await c.post("/api/matches/demo/predictions",headers=fan,json=p)).status_code,409)
            self.assertEqual((await c.post("/api/matches/demo/predictions",headers=fan,json={**p,"over":0})).status_code,409)
            # Admin simulates rapidly until predicted over has settled.
            for i in range(90):
                predictions=(await c.get("/api/matches/demo/predictions",headers=fan)).json()["predictions"]
                if predictions[0]["points"] is not None:break
                r=await c.post("/api/matches/demo/simulate",headers=admin);self.assertEqual(r.status_code,200)
            else:self.fail("Prediction did not settle")
            actual=predictions[0]["actual"]; expected=0 if actual=="void" else points("6-10",actual)
            self.assertEqual(predictions[0]["points"],expected)
            board=(await c.get("/api/matches/demo/leaderboard")).json()["leaderboard"]
            self.assertEqual(board[0]["points"],expected)
            self.assertEqual((await c.post("/api/matches/demo/chat",headers=fan,json={"text":"You are an idiot"})).status_code,422)
            for i in range(4):self.assertEqual((await c.post("/api/matches/demo/chat",headers=fan,json={"text":f"Great match {i}!"})).status_code,200)
            self.assertEqual((await c.post("/api/matches/demo/chat",headers=fan,json={"text":"One more"})).status_code,429)
            ask=await c.post("/api/matches/demo/ask",json={"question":"Who is the top scorer?"})
            self.assertEqual(ask.status_code,200);self.assertIn("answer",ask.json())
            refusal=await c.post("/api/matches/demo/ask",json={"question":"what is the weather tomorrow?"})
            self.assertTrue("not available" in refusal.json()["answer"] or "don't have" in refusal.json()["answer"])
            events=(await c.get("/api/matches/demo/balls?since=0")).json()["balls"]
            self.assertEqual([b["seq"] for b in events],list(range(1,len(events)+1)))
            self.assertTrue(all(b["commentary"] for b in events))
            since=events[-1]["seq"]
            sockets=await asyncio.gather(*[websockets.connect(f"ws://127.0.0.1:{self.port if i%2 else self.second}/ws?matchId=demo&since={since}") for i in range(50)])
            async def next_ball(ws, after):
                while True:
                    msg=json.loads(await asyncio.wait_for(ws.recv(),timeout=6))
                    if msg["type"]=="ball" and msg["seq"]>after:return msg
            try:
                # Verify three consecutive broadcasts to every independent client.
                last=since
                spreads=[]
                from datetime import datetime,timezone
                for _ in range(3):
                    async def sample(sock):
                        ball=await next_ball(sock,last)
                        return ball,time.monotonic()
                    results=await asyncio.gather(*[sample(s) for s in sockets])
                    seqs={b["seq"] for b,t in results}
                    self.assertEqual(seqs,{last+1})
                    spread=max(t for b,t in results)-min(t for b,t in results)
                    self.assertLess(spread,1.0)
                    spreads.append(spread)
                    for ball,_ in results:
                        self.assertLess((datetime.now(timezone.utc)-datetime.fromisoformat(ball["timestamp"])).total_seconds(),1.0)
                    last=results[0][0]["seq"]
                print("50-client fanout spreads for 3 consecutive balls: "+", ".join(f"{t*1000:.1f}ms" for t in spreads))
            finally:await asyncio.gather(*[s.close() for s in sockets])
            for _ in range(3):await c.post("/api/matches/demo/simulate",headers=admin)
            replay=(await c.get("/api/matches/demo/balls",params={"since":last})).json()["balls"]
            self.assertGreaterEqual(len(replay),3)
            async with websockets.connect(self.ws+"&since="+str(last)) as ws:
                got=[]
                for obj in replay:
                    b=await next_ball(ws,last);got.append(b["seq"])
                self.assertEqual(got,[b["seq"] for b in replay])
                live=await next_ball(ws,got[-1]);self.assertEqual(live["seq"],got[-1]+1)
