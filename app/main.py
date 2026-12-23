from . import controls
import asyncio, contextlib, json, re, secrets, psycopg2, time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import ai, auth
from .bus import Bus
from .config import ROOT, BALL_INTERVAL, LLM_API_KEY, env
from .cricket import (CLUBS, fixture, teams_for, MAX_OVERS, BUCKETS, apply_delivery, random_delivery, bucket, points, commentary_options, next_innings)
from .db import connect, read_state, balls_after, dumps, loads

class Signup(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=8,max_length=128)
    name: str = Field(min_length=1,max_length=40)

class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)

class Prediction(BaseModel):
    innings: int
    over: int
    bucket: str
    cycle: int | None = None

class Chat(BaseModel):
    text: str = Field(min_length=1,max_length=300)

class Ask(BaseModel):
    question: str = Field(min_length=1,max_length=500)

class Hub:
    def __init__(self):
        self.clients = set()
    def publish(self, message):
        # No socket I/O here: every client has an independent ordered writer.
        for queue in tuple(self.clients):
            try: queue.put_nowait(message)
            except asyncio.QueueFull:
                self.clients.discard(queue)
                # Slow peers must reconnect & replay, never silently drop a ball.
                while not queue.empty(): queue.get_nowait()
                queue.put_nowait(None)

class MatchService:
    def __init__(self):
        self.db=connect()
        self.db.execute("CREATE INDEX IF NOT EXISTS balls_fixture_seq ON balls(cycle,seq)")
        self.db.execute("ALTER TABLE chat ADD COLUMN IF NOT EXISTS cycle INTEGER")
        self.key=auth.secret(self.db)
        self.hub=Hub()
        self.bus=Bus(self.hub,self.db)
        self.ai_queue=asyncio.Queue(maxsize=256)
        self.rate=defaultdict(deque)
        self.auth_rate=defaultdict(deque)
        email,password=env("ADMIN_EMAIL").strip().lower(),env("ADMIN_PASSWORD")
        if email and len(password)>=8:
            self.db.execute("INSERT INTO users(email,name,password,role) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                            (email,"Match Admin",auth.hash_password(password),"admin"))

    def leaderboard(self):
        rows=self.db.execute("""SELECT u.id,u.name,COALESCE(SUM(p.points),0) AS points,
                    COUNT(p.id) AS predictions, SUM(CASE WHEN p.points=10 THEN 1 ELSE 0 END) AS correct
                    FROM predictions p JOIN users u ON u.id=p.user_id GROUP BY u.id
                    ORDER BY points DESC,correct DESC,u.id LIMIT 100""").fetchall()
        return [dict(rank=i+1,userId=r["id"],name=r["name"],points=r["points"],predictions=r["predictions"],correct=r["correct"]) for i,r in enumerate(rows)]

    def recent_chat(self):
        return [dict(r) for r in self.db.execute("""SELECT * FROM (SELECT c.id,c.cycle,c.text,c.created_at AS "createdAt",u.name,u.id AS "userId"
                FROM chat c JOIN users u ON u.id=c.user_id
                WHERE c.cycle=(SELECT (value::json->>'cycle')::int FROM settings WHERE key='state') ORDER BY c.id DESC LIMIT 60) ORDER BY id""")]

    def window(self, state):
        if state.get("ended"):return dict(cycle=state["cycle"]+1,innings=1,over=1)
        if state["completed"]: s=next_innings(state)
        else: s=state
        current=s["legalBalls"]//6+1
        over=current+int(s["overStarted"])
        if over>MAX_OVERS:
            s=next_innings(s);over=1
        return dict(cycle=s["cycle"],innings=s["innings"],over=over)

    def match(self):
        s=read_state(self.db)
        seq=self.db.execute("SELECT COALESCE(MAX(seq),0) FROM balls").fetchone()[0]
        return dict(id="demo",title=" vs ".join(t["name"] for t in teams_for(s)),status="completed" if controls.finished(s) else "paused" if s.get("pause") and not s["pause"]["queued"] else "live",format="T6",venue="Virtual Cricket Arena",
                    control=controls.control(s),teams=teams_for(s), score=s, seq=seq, oversLimit=MAX_OVERS, predictionWindow=self.window(s), aiConfigured=bool(LLM_API_KEY))

    def deliver(self):
        db=self.db
        db.execute("BEGIN")
        try:
            db.execute("SELECT key FROM settings WHERE key='state' FOR UPDATE")
            state=read_state(db)
            seq=db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM balls").fetchone()[0]
            previous=controls.control(state)
            result=controls.advance(db,state,seq)
            if result is None:
                db.execute("ROLLBACK")
                return None
            state,ball=result
            ball["timestamp"]=datetime.now(timezone.utc).isoformat()
            ball["predictionWindow"]=self.window(state)
            fallback=commentary_options(ball)[0]
            status="pending" if LLM_API_KEY else "fallback"
            db.execute("INSERT INTO balls VALUES(%s,%s,%s,%s,%s,%s,%s)",(seq,ball["cycle"],ball["innings"],ball["over"],dumps(ball),fallback,status))
            db.execute("UPDATE settings SET value=%s WHERE key='state'",(dumps(state),))
            if ball["overEnded"] or ball["inningsEnded"]:
                actual=bucket(ball["overRuns"])
                rows=db.execute("SELECT id,bucket FROM predictions WHERE cycle=%s AND innings=%s AND over_no=%s AND points IS NULL",
                                (ball["cycle"],ball["innings"],ball["over"])).fetchall()
                for row in rows:
                    db.execute("UPDATE predictions SET points=%s,actual=%s WHERE id=%s",(points(row["bucket"],actual),actual,row["id"]))
                if ball["inningsEnded"]:
                    db.execute("UPDATE predictions SET points=0,actual='void' WHERE cycle=%s AND innings=%s AND points IS NULL",(ball["cycle"],ball["innings"]))
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK");raise
        event=dict(ball,commentary=fallback,commentaryStatus=status)
        self.bus.publish(event)  # persisted first, delivered before any LLM call
        if controls.control(state)!=previous:self.bus.publish(controls.control(state))
        if ball["overEnded"] or ball["inningsEnded"]:
            self.bus.publish({"type":"leaderboard","leaderboard":self.leaderboard()})
        if ball["inningsEnded"]:
            self.bus.publish({"type":"innings_summary","cycle":state["cycle"],"innings":state["innings"],
                              "highlights":ai.summary_options(state)[:3],"summaryStatus":"pending" if LLM_API_KEY else "fallback"})
        if LLM_API_KEY:
            try: self.ai_queue.put_nowait(ball)
            except asyncio.QueueFull:
                db.execute("UPDATE balls SET ai_status='fallback' WHERE seq=%s",(seq,))
        return event

    async def simulator(self):
        while True:
            if not getattr(self,"leader",False):
                self.leader=self.db.execute("SELECT pg_try_advisory_lock(937102)").fetchone()[0]
            if self.leader:
                self.deliver()
            await asyncio.sleep(BALL_INTERVAL)

    async def commentary_worker(self):
        while True:
            ball=await self.ai_queue.get()
            line,status=await ai.commentary(ball)
            self.db.execute("UPDATE balls SET commentary=%s,ai_status=%s WHERE seq=%s",(line,status,ball["seq"]))
            self.bus.publish({"type":"commentary","seq":ball["seq"],"commentary":line,"commentaryStatus":status})
            if ball["inningsEnded"]:
                highlights,summary_status=await ai.innings_summary(ball["score"])
                self.bus.publish({"type":"innings_summary","cycle":ball["cycle"],"innings":ball["innings"],"highlights":highlights,"summaryStatus":summary_status})
            self.ai_queue.task_done()

    def limit(self, store, key, max_count, seconds):
        now=time.monotonic()
        q=store[key]
        while q and now-q[0]>=seconds:q.popleft()
        if len(q)>=max_count: raise HTTPException(429,"Too many requests. Try again shortly.",headers={"Retry-After":str(seconds)})
        q.append(now)

@asynccontextmanager
async def lifespan(app):
    svc=MatchService();app.state.svc=svc
    # Resume unfinished commentary from a previous process.
    if LLM_API_KEY:
        for row in svc.db.execute("SELECT payload FROM balls WHERE ai_status='pending' ORDER BY seq DESC LIMIT 256"):
            svc.ai_queue.put_nowait(loads(row["payload"]))
    else:
        svc.db.execute("UPDATE balls SET ai_status='fallback' WHERE ai_status='pending'")
    await svc.bus.start()
    tasks=[asyncio.create_task(svc.simulator())]+[asyncio.create_task(svc.commentary_worker()) for _ in range(4)]
    try: yield
    finally:
        for t in tasks:t.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        await svc.bus.close()
        svc.db.close()

app=FastAPI(title="Krikbuzz Live API",version="1.0.0",lifespan=lifespan)

@app.middleware("http")
async def security_headers(request, call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"]="DENY"
    if request.url.path=="/":
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' ws: wss:; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    if request.url.path.startswith("/api/"): response.headers["Cache-Control"]="no-store"
    return response
def service(request): return request.app.state.svc
def match_id(id):
    if id!="demo": raise HTTPException(404,"Match not found")

def require_user(request, admin=False):
    svc=service(request)
    header=request.headers.get("authorization","")
    user_id=auth.token_user(header[7:],svc.key) if header.lower().startswith("bearer ") else None
    row=svc.db.execute("SELECT * FROM users WHERE id=%s",(user_id,)).fetchone() if user_id else None
    if not row: raise HTTPException(401,"Sign in to continue",headers={"WWW-Authenticate":"Bearer"})
    if admin and row["role"]!="admin": raise HTTPException(403,"Admin access required")
    return row

@app.get("/api/health")
async def health(): return {"status":"ok"}

@app.post("/api/auth/signup")
async def signup(body:Signup, request:Request):
    svc=service(request);svc.limit(svc.auth_rate,request.client.host,120,60)
    email=body.email.strip().lower();name=body.name.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or not name: raise HTTPException(422,"Enter a valid email and name")
    pwd=await asyncio.to_thread(auth.hash_password,body.password)
    try:
        uid=svc.db.execute("INSERT INTO users(email,name,password,role) VALUES (%s,%s,%s,%s) RETURNING id",(email,name,pwd,"fan")).fetchone()[0]
    except psycopg2.IntegrityError: raise HTTPException(409,"Email already registered")
    row=svc.db.execute("SELECT * FROM users WHERE id=%s",(uid,)).fetchone()
    return {"token":auth.token_for(uid,svc.key),"user":auth.public_user(row)}

@app.post("/api/auth/login")
async def login(body:Login, request:Request):
    svc=service(request);svc.limit(svc.auth_rate,request.client.host,120,60)
    row=svc.db.execute("SELECT * FROM users WHERE email=%s",(body.email.strip().lower(),)).fetchone()
    # Run the same costly hash even if the user does not exist.
    valid=await asyncio.to_thread(auth.verify_password,body.password,row["password"] if row else "0"*32+"$"+"0"*64)
    if not row or not valid: raise HTTPException(401,"Invalid email or password")
    return {"token":auth.token_for(row["id"],svc.key),"user":auth.public_user(row)}

@app.get("/api/matches")
async def matches(request:Request): return {"matches":[service(request).match()]}

@app.get("/api/matches/{id}")
async def match(id:str,request:Request):
    match_id(id);return service(request).match()

@app.get("/api/matches/{id}/balls")
async def balls(id:str,request:Request,since:int=0):
    match_id(id);return {"balls":balls_after(service(request).db,max(0,since))}

def describe_game(first,last):
    score=last["score"]
    teams=teams_for(score)
    return dict(cycle=last["cycle"],teams=[t["code"] for t in teams],
                start=first["timestamp"],score=score,
                status="completed" if score["innings"]==2 and score["completed"] else "live")

@app.get("/api/matches/demo/fixtures")
async def fixtures(request:Request,before:int=0):
    db=service(request).db
    state=read_state(db)
    now=state["cycle"]
    # Read just the first and last snapshots for each visible game.
    rows=db.execute("""WITH bounds AS (
        SELECT cycle,MIN(seq) AS lo,MAX(seq) AS hi FROM balls
        WHERE cycle<=%s AND cycle>0 GROUP BY cycle ORDER BY cycle DESC LIMIT 13)
        SELECT a.payload,b.payload FROM bounds
        JOIN balls a ON a.seq=lo JOIN balls b ON b.seq=hi ORDER BY bounds.cycle DESC""",
        (min(now,before-1) if before else now,)).fetchall()
    games=[describe_game(loads(r[0]),loads(r[1])) for r in rows[:12]]
    remaining=(2-state["innings"])*36+36-state["legalBalls"]
    if state["completed"]: remaining=36 if state["innings"]==1 else 0
    controls.enrich(db,state,games)
    upcoming=controls.schedule(state,remaining) if not before else []
    return dict(games=games,upcoming=upcoming,more=len(rows)>12,
                names={k:t["name"] for k,t in CLUBS.items()})

@app.get("/api/matches/demo/fixtures/{cycle}")
async def fixture_detail(cycle:int,request:Request):
    db=service(request).db
    rows=db.execute("SELECT payload,commentary,ai_status FROM balls WHERE cycle=%s ORDER BY innings,seq",(cycle,))
    balls=[dict(loads(r[0]),commentary=r[1],commentaryStatus=r[2]) for r in rows]
    if not balls: raise HTTPException(404,"This game has no recorded deliveries yet.")
    game=describe_game(balls[0],balls[-1])
    controls.enrich(db,read_state(db),[game])
    return dict(**game,balls=balls)

@app.get("/api/matches/{id}/leaderboard")
async def leaderboard(id:str,request:Request):
    match_id(id);return {"leaderboard":service(request).leaderboard()}

@app.get("/api/matches/{id}/chat")
async def chats(id:str,request:Request):
    match_id(id);return {"messages":service(request).recent_chat()}

@app.get("/api/matches/{id}/predictions")
async def my_predictions(id:str,request:Request):
    match_id(id);u=require_user(request)
    svc=service(request)
    return {"predictions":[dict(r) for r in svc.db.execute("SELECT cycle,innings,over_no AS \"over\",bucket,points,actual FROM predictions WHERE user_id=%s ORDER BY id DESC LIMIT 50",(u["id"],))]}

@app.post("/api/matches/{id}/predictions")
async def prediction(id:str,body:Prediction,request:Request):
    match_id(id);u=require_user(request);svc=service(request)
    if body.bucket not in BUCKETS:raise HTTPException(422,"Invalid runs bucket")
    svc.db.execute("BEGIN")
    try:
        svc.db.execute("SELECT key FROM settings WHERE key='state' FOR UPDATE")
        window=svc.window(read_state(svc.db))
        cycle=body.cycle if body.cycle is not None else window["cycle"]
        if (cycle,body.innings,body.over)!=(window["cycle"],window["innings"],window["over"]):
            raise HTTPException(409,"Prediction is locked or not yet open. Predict the next over.")
        svc.db.execute("INSERT INTO predictions(user_id,cycle,innings,over_no,bucket) VALUES(%s,%s,%s,%s,%s)",(u["id"],cycle,body.innings,body.over,body.bucket))
        svc.db.execute("COMMIT")
    except psycopg2.IntegrityError:
        svc.db.execute("ROLLBACK")
        raise HTTPException(409,"You already predicted this over")
    except BaseException:
        svc.db.execute("ROLLBACK")
        raise
    svc.bus.publish({"type":"leaderboard","leaderboard":svc.leaderboard()})
    return {"prediction":dict(window,bucket=body.bucket,points=None)}

@app.post("/api/matches/{id}/chat")
async def chat(id:str,body:Chat,request:Request):
    match_id(id);u=require_user(request);svc=service(request)
    text=body.text.strip()
    if not text:raise HTTPException(422,"Message cannot be empty")
    if not await svc.bus.allow_chat(u["id"]): raise HTTPException(429,"Five messages per ten seconds")
    cycle=read_state(svc.db)["cycle"]
    allowed=await ai.moderate(text)
    if allowed is None:raise HTTPException(503,"Moderation unavailable. Please retry later.")
    if not allowed:raise HTTPException(422,"Message blocked by moderation. Keep the chat respectful.")
    ts=datetime.now(timezone.utc).isoformat()
    mid=svc.db.execute("INSERT INTO chat(user_id,text,created_at,cycle) VALUES(%s,%s,%s,%s) RETURNING id",(u["id"],text,ts,cycle)).fetchone()[0]
    msg=dict(id=mid,cycle=cycle,userId=u["id"],name=u["name"],text=text,createdAt=ts)
    svc.bus.publish({"type":"chat","message":msg});return {"message":msg}

@app.post("/api/matches/{id}/ask")
async def ask(id:str,body:Ask,request:Request):
    match_id(id);svc=service(request)
    state=read_state(svc.db)
    row=svc.db.execute("SELECT * FROM balls ORDER BY seq DESC LIMIT 1").fetchone()
    latest=dict(loads(row["payload"]),commentary=row["commentary"]) if row else None
    prior_row=svc.db.execute("SELECT payload FROM balls WHERE cycle=%s AND innings=1 ORDER BY seq DESC LIMIT 1",(state["cycle"],)).fetchone() if state["innings"]==2 else None
    prior=loads(prior_row["payload"])["score"] if prior_row else None
    result=await ai.ask(body.question,state,latest,prior)
    return {"answer":result}

@app.post("/api/matches/demo/control")
async def operate(body:controls.Command,request:Request):
    require_user(request,admin=True)
    svc=service(request)
    db=svc.db
    db.execute("BEGIN")
    try:
        state=loads(db.execute("SELECT value FROM settings WHERE key='state' FOR UPDATE").fetchone()[0])
        controls.change(db,state,body)
        db.execute("UPDATE settings SET value=%s WHERE key='state'",(dumps(state),))
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise
    event=controls.control(state)
    svc.bus.publish(event)
    if body.action=="end":svc.bus.publish({"type":"leaderboard","leaderboard":svc.leaderboard()})
    return event

@app.post("/api/matches/{id}/simulate")
async def simulate(id:str,request:Request):
    match_id(id);require_user(request,admin=True);return {"ball":service(request).deliver()}

@app.websocket("/ws")
async def ws(websocket:WebSocket,matchId:str="demo",since:int=0):
    if matchId!="demo":await websocket.close(code=1008);return
    await websocket.accept()
    svc=websocket.app.state.svc
    # Register in the same event loop turn as the snapshot. Deduplicate delayed Redis events.
    backlog=balls_after(svc.db,max(0,since))
    queue=asyncio.Queue(maxsize=1024)
    svc.hub.clients.add(queue)
    queue.put_nowait(controls.control(read_state(svc.db)))
    async def writer():
        cursor=max(0,since)
        for ball in backlog:
            await websocket.send_json(ball)
            cursor=ball["seq"]
        while True:
            msg=await queue.get()
            if msg is None:
                await websocket.close(code=1013);return
            if msg["type"]=="ball":
                if msg["seq"]<=cursor: continue
                cursor=msg["seq"]
            await websocket.send_json(msg)
    async def reader():
        while True: await websocket.receive_text()
    tasks=[asyncio.create_task(writer()),asyncio.create_task(reader())]
    try:
        await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
    finally:
        svc.hub.clients.discard(queue)
        for task in tasks: task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)

@app.get("/")
async def index():return FileResponse(ROOT/"static"/"index.html")
@app.get("/sw.js")
async def sw():return FileResponse(ROOT/"static"/"sw.js",media_type="application/javascript",headers={"Service-Worker-Allowed":"/"})
app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")
