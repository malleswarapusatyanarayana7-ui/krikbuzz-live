"""Match operations. Call change and advance under the same state lock as a delivery."""
from datetime import datetime, timezone, timedelta
from typing import Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field, AwareDatetime
from .cricket import CLUBS, fresh, fixture, apply_delivery, random_delivery
from .db import dumps, loads
from .config import BALL_INTERVAL

class Command(BaseModel):
    action: Literal["schedule","reset","notice","pause","resume","end"]
    cycle: int = Field(ge=1)
    teams: list[str] = Field(default_factory=list,max_length=2)
    start: AwareDatetime | None = None
    message: str = Field(default="",max_length=180)
    seconds: int = Field(default=60,ge=0,le=3600)
    afterOver: bool = True
    targetOver: int | None = Field(default=None,ge=1,le=6)
    innings: int | None = None

def finished(s):
    return s.get("ended") or (s["innings"]==2 and s["completed"])

def now():
    return datetime.now(timezone.utc)

def control(s):
    return dict(type="control",cycle=s["cycle"],ended=bool(s.get("ended")),
                pause=s.get("pause"),notice=s.get("notice"),plans=s.get("plans",{}),
                history=s.get("history",[]),revision=s.get("revision",0))

def announce(s,text):
    s["notice"]=text
    row=dict(text=text,innings=s["innings"],over=s["overs"],time=now().isoformat())
    s["history"]=(s.get("history",[])+[row])[-30:]

def begin(s):
    p=s["pause"]
    p["queued"]=False
    p["until"]=(now()+timedelta(seconds=p["seconds"])).isoformat() if p["seconds"] else None
    announce(s,p["message"])

def change(db,s,cmd):
    action=cmd.action
    message=cmd.message.strip()
    key=str(cmd.cycle)
    if action in ("schedule","reset"):
        if not s["cycle"]<cmd.cycle<=s["cycle"]+6:
            raise HTTPException(409,"Choose one of the next six games.")
        plans=s.setdefault("plans",{})
        if action=="reset":
            plans.pop(key,None)
        else:
            if len(set(cmd.teams))!=2 or not set(cmd.teams)<=CLUBS.keys():
                raise HTTPException(422,"Select two different teams.")
            if cmd.start and cmd.start<=now():
                raise HTTPException(422,"Select a future time or leave it blank.")
            plans[key]=dict(teams=cmd.teams,start=cmd.start.isoformat() if cmd.start else None)
    elif cmd.cycle!=s["cycle"] or finished(s):
        raise HTTPException(409,"This match has finished. Check the current game.")
    elif action=="end":
        s.pop("pause",None)
        s["ended"]=True
        announce(s,"Match abandoned · No result"+(" · "+message if message else ""))
        db.execute("UPDATE predictions SET points=0,actual='void' WHERE cycle=%s AND points IS NULL",(cmd.cycle,))
    elif action=="resume":
        p=s.pop("pause",None)
        if not p: raise HTTPException(409,"There is no break to cancel.")
        announce(s,"Break cancelled" if p["queued"] else "Play resumed")
    elif action=="notice":
        if message: announce(s,message)
        else: s.pop("notice",None)
    else:
        if s.get("pause"): raise HTTPException(409,"Cancel the existing break first.")
        if not message: raise HTTPException(422,"Enter a reason for the break.")
        if cmd.targetOver and (cmd.innings!=s["innings"] or s["legalBalls"]>6*cmd.targetOver or (s["legalBalls"]==6*cmd.targetOver and s["overStarted"])):
            raise HTTPException(409,"This over has passed. Choose another break time.")
        s["pause"]=dict(message=message,seconds=cmd.seconds,queued=cmd.afterOver,targetOver=cmd.targetOver)
        if cmd.afterOver and cmd.targetOver and cmd.targetOver*6>s["legalBalls"] and not s["completed"]:
            s["revision"]=s.get("revision",0)+1
            return
        if not cmd.afterOver or (not s["overStarted"] and s["legalBalls"]>0) or s["completed"]:
            begin(s)
    s["revision"]=s.get("revision",0)+1

def advance(db,s,seq):
    p=s.get("pause")
    if p and not p["queued"]:
        if not p["until"] or datetime.fromisoformat(p["until"])>now(): return None
        del s["pause"]
        announce(s,"Play resumed")
        s["revision"]=s.get("revision",0)+1
    plans=s.pop("plans",{})
    revision=s.get("revision",0)
    if finished(s):
        cycle=s["cycle"]+1
        plan=plans.pop(str(cycle),{})
        if plan.get("start") and datetime.fromisoformat(plan["start"])>now(): return None
        if s.get("history") or s.get("ended"):
            db.execute("INSERT INTO settings VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       ("game:"+str(s["cycle"]),dumps(control(s))))
        s=fresh(cycle,pair=plan.get("teams"))
        revision+=1
    meta={k:s.pop(k) for k in ("notice","pause","history") if k in s}
    state,ball=apply_delivery(s,random_delivery(),seq)
    state.update(meta,plans=plans,revision=revision)
    if state.get("pause") and (ball["inningsEnded"] or (ball["overEnded"] and ball["over"] >= (state["pause"].get("targetOver") or 1))):
        if finished(state): state.pop("pause")
        else: begin(state)
        state["revision"]+=1
    return state,ball

def enrich(db,s,games):
    by_id={g["cycle"]:g for g in games}
    if not games:return
    for row in db.execute("SELECT value FROM settings WHERE key=ANY(%s)",(["game:"+str(c) for c in by_id],)):
        info=loads(row[0])
        by_id[info["cycle"]]["control"]=info
    if s["cycle"] in by_id: by_id[s["cycle"]]["control"]=control(s)
    for g in games:
        if g.get("control",{}).get("ended"):g["status"]="completed"

def schedule(s,remaining):
    start=now()+timedelta(seconds=BALL_INTERVAL*(1+(0 if finished(s) else remaining)))
    pause=s.get("pause")
    if pause:
        if pause.get("until"): start+=max(timedelta(),datetime.fromisoformat(pause["until"])-now())
        elif pause["queued"]:start+=timedelta(seconds=pause["seconds"])
    games=[]
    for cycle in range(s["cycle"]+1,s["cycle"]+7):
        plan=s.get("plans",{}).get(str(cycle),{})
        if plan.get("start"):start=max(start,datetime.fromisoformat(plan["start"]))
        games.append(dict(cycle=cycle,teams=plan.get("teams",fixture(cycle)),start=start.isoformat(),status="upcoming"))
        start+=timedelta(seconds=72*BALL_INTERVAL)
    return games
