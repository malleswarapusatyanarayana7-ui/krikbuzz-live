"""Pure match-domain functions. All score counters are derived from deliveries."""
from copy import deepcopy
import random

TEAMS = [
    {"code": "IND", "name": "India", "players": ["Aarav Sharma", "Rohan Gill", "Dev Kohli", "Ishan Rao", "Kabir Patel", "Arjun Verma", "Dhruv Singh", "Nikhil Das", "Varun Shah", "Kunal Yadav", "Jay Mehta"]},
    {"code": "AUS", "name": "Australia", "players": ["Mason Clarke", "Oliver Reed", "Jack Wilson", "Noah Smith", "Cooper Hayes", "Liam Scott", "Lucas Mitchell", "Ethan Brown", "Archie Green", "Max Taylor", "Finn Marsh"]},
]

def squad(code,name,first,last):
    return dict(code=code,name=name,players=[a+" "+b for a,b in zip(first.split(),last.split(),strict=True)])

CLUBS={t['code']:t for t in TEAMS+[
    squad("ENG","England","James Ollie Ben Harry Chris Jude Tom George Oscar Felix Theo","Field Miller Davies Parker Rhodes Brooks Shaw Carter Wood Hart Cole"),
    squad("NZ","New Zealand","Sam Liam Kane Rory Henry Finn Ben Nate Cole Alex Daniel","Cooper Ward King Elliot Lane Page Cook Bell White Walker Hunt"),
    squad("SA","South Africa","Aiden Josh Ryan Luca Ben Carl Pieter Kyle Jake Dean Matthew","Jacobs Smith Ross Adams Meyer Stone Steyn Smit Williams Thomas Lewis"),
    squad("PAK","Pakistan","Ali Imran Hassan Faraz Adil Shahid Ahmed Umar Hamza Saad Bilal","Raza Malik Khan Abbas Qadir Ahmed Tariq Aslam Zafar Shah Ali"),
    squad("SL","Sri Lanka","Nimal Dasun Kusal Ravi Dev Anil Asela Sahan Mahesh Kasun Dilan","Silva Perera Fernando Jayasuriya Mendis Dias Rodrigo Costa Gunasekara Kumara Senanayake"),
    squad("WI","West Indies","Andre Jason Shane Kyle Evan Darren Kieron Fabian Jaden Nicholas Brandon","Clarke Joseph Hall Clarke King Phillips James Allen Taylor Campbell Green")
]}
SERIES=[("IND","AUS"),("ENG","NZ"),("SA","PAK"),("SL","WI"),
        ("IND","ENG"),("AUS","SA"),("NZ","SL"),("PAK","WI"),
        ("IND","NZ"),("AUS","ENG"),("SA","WI"),("PAK","SL")]

def fixture(cycle):
    return SERIES[(cycle-1)%len(SERIES)]

def teams_for(state):
    codes=[state["battingTeam"],state["bowlingTeam"]]
    if state["innings"]==2: codes.reverse()
    return [CLUBS[c] for c in codes]

MAX_OVERS = 6
BUCKETS = ("0-5", "6-10", "11+")

def bucket(runs):
    return "0-5" if runs <= 5 else "6-10" if runs <= 10 else "11+"

def points(predicted, actual):
    return 10 if predicted == actual else 3 if abs(BUCKETS.index(predicted)-BUCKETS.index(actual)) == 1 else 0

def over_label(legal):
    return f"{legal // 6}.{legal % 6}"

def fresh(cycle=1, innings=1, first_score=None, pair=None):
    pair=pair or fixture(cycle)
    team=CLUBS[pair[innings-1]]
    return dict(cycle=cycle, innings=innings, runs=0, wickets=0, legalBalls=0,
                overs="0.0", runRate=0.0, extras=0, overRuns=0, overStarted=False, freeHit=False,
                battingTeam=team["code"], bowlingTeam=pair[2-innings],
                striker=team["players"][0], nonStriker=team["players"][1], nextBatter=2,
                batters={}, bowlers={}, completed=False, firstScore=first_score, target=first_score+1 if first_score is not None else None)

def next_innings(state):
    return fresh(state["cycle"], 2, state["runs"], (state["battingTeam"],state["bowlingTeam"])) if state["innings"] == 1 else fresh(state["cycle"]+1)

def random_delivery():
    event = random.choices(["0", "1", "2", "3", "4", "6", "W", "WD", "NB"], [27, 29, 11, 3, 13, 6, 5, 4, 2])[0]
    return dict(batRuns=0 if event in ("W","WD","NB") else int(event),
                extras=1 if event in ("WD","NB") else 0,
                extraType={"WD":"wide","NB":"no-ball"}.get(event),
                wicket=event=="W")

def apply_delivery(state, delivery, seq):
    """Preserve the batting order and rotate strike for odd bat runs / end of over.
    Demo supports singles of wide/no-ball, no wicket on illegal balls, no run-outs."""
    s = deepcopy(state)
    if s["completed"]:
        s = next_innings(s)
    legal = delivery["extraType"] not in ("wide", "no-ball")
    runs = delivery["batRuns"] + delivery["extras"]
    wicket = bool(delivery["wicket"] and legal and not s["freeHit"])
    s["freeHit"] = delivery["extraType"] == "no-ball" or (not legal and s["freeHit"])
    over = s["legalBalls"] // 6 + 1
    ball_in_over = s["legalBalls"] % 6 + 1
    batter = s["striker"]
    bowling = CLUBS[s["bowlingTeam"]]["players"]
    bowler = bowling[7+(over-1)%4]
    bat = s["batters"].setdefault(batter, {"runs":0,"balls":0,"fours":0,"sixes":0,"out":False})
    bowl = s["bowlers"].setdefault(bowler, {"runs":0,"legalBalls":0,"wickets":0})
    bat["runs"] += delivery["batRuns"]
    # Wides and unhit no-balls do not count as balls faced in this demo.
    bat["balls"] += int(legal or delivery["batRuns"] > 0)
    bat["fours"] += int(delivery["batRuns"] == 4)
    bat["sixes"] += int(delivery["batRuns"] == 6)
    bowl["runs"] += runs
    bowl["legalBalls"] += int(legal)
    bowl["wickets"] += int(wicket)
    s["runs"] += runs
    s["extras"] += delivery["extras"]
    s["legalBalls"] += int(legal)
    s["wickets"] += int(wicket)
    s["overRuns"] += runs
    s["overStarted"] = True
    if wicket:
        bat["out"] = True
        if s["nextBatter"] < 11:
            s["striker"] = CLUBS[s["battingTeam"]]["players"][s["nextBatter"]]
            s["nextBatter"] += 1
    elif delivery["batRuns"] % 2:
        s["striker"], s["nonStriker"] = s["nonStriker"], s["striker"]
    over_ended = legal and s["legalBalls"] % 6 == 0
    total_over_runs = s["overRuns"]
    if over_ended:
        s["striker"], s["nonStriker"] = s["nonStriker"], s["striker"]
        s["overStarted"] = False
        s["overRuns"] = 0
    s["overs"] = over_label(s["legalBalls"])
    s["runRate"] = round(s["runs"]*6/s["legalBalls"], 2) if s["legalBalls"] else 0.0
    s["completed"] = (s["legalBalls"] >= MAX_OVERS*6 or s["wickets"] >= 10 or
                      (s["target"] is not None and s["runs"] >= s["target"]))
    mark = "W" if wicket else "WD" if delivery["extraType"]=="wide" else "NB" if delivery["extraType"]=="no-ball" else str(delivery["batRuns"])
    ball = dict(type="ball", matchId="demo", seq=seq, cycle=s["cycle"], innings=s["innings"],
                over=over, ball=ball_in_over, overLabel=f"{over-1}.{ball_in_over}", legal=legal,
                batter=batter, bowler=bowler, batRuns=delivery["batRuns"], extras=delivery["extras"],
                extraType=delivery["extraType"], runs=runs, wicket=wicket, mark=mark,
                overEnded=over_ended, overRuns=total_over_runs, inningsEnded=s["completed"],
                score={k:s[k] for k in ("cycle","innings","runs","wickets","legalBalls","overs","runRate","extras","battingTeam","bowlingTeam","striker","nonStriker","batters","bowlers","target","firstScore","completed","overStarted")})
    return s, ball

def commentary_options(ball):
    batter, bowler, mark = ball["batter"], ball["bowler"], ball["mark"]
    if mark == "W": return [f"Wicket! {bowler} dismisses {batter}.", f"{batter} is out — a wicket for {bowler}."]
    if mark == "WD": return [f"Wide from {bowler}; one extra.", f"{bowler} concedes a wide."]
    if mark == "NB": return [f"No-ball from {bowler}; one extra.", f"{bowler} is called for a no-ball."]
    if mark == "4": return [f"Four! {batter} finds the boundary.", f"{batter} scores four off {bowler}."]
    if mark == "6": return [f"Six! {batter} scores a maximum.", f"{batter} hits six off {bowler}."]
    if mark == "0": return [f"Dot ball from {bowler} to {batter}.", f"No run for {batter}."]
    return [f"{batter} takes {mark} run{'s' if mark!='1' else ''}.", f"{mark} to {batter} off {bowler}."]
