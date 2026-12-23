import { Admin, Notice } from "./Admin.jsx";
import { Schedule, names } from "./Fixtures.jsx";
import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
const base = "/api/matches/demo";
function read(k) {
  try {
    return JSON.parse(localStorage.getItem(k));
  } catch {
    return null;
  }
}
function save(k, v) {
  try {
    localStorage.setItem(k, JSON.stringify(v));
  } catch {}
}
async function api(url, body) {
  const auth = read("session");
  const res = await fetch(url, {
    method: body ? "POST" : "GET",
    headers: {
      "Content-Type": "application/json",
      ...(auth ? { Authorization: "Bearer " + auth.token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check your input and try again.",
    );
  return data;
}
function Heading({ tag, title, children }) {
  return (
    <div className="panel-head">
      <div>
        <div className="eyebrow">{tag}</div>
        <h2>{title}</h2>
      </div>
      {children}
    </div>
  );
}
function Chip({ b }) {
  return (
    <span
      className={
        "chip " +
        (b.wicket
          ? "wicket"
          : b.mark === "6"
            ? "six"
            : b.mark === "4"
              ? "boundary"
              : b.extraType
                ? "extra"
                : "")
      }
    >
      {b.mark}
    </span>
  );
}
function Score({ balls, ended }) {
  const s = balls[0]?.score;
  if (!s)
    return (
      <section className="score-panel">Waiting for the live score…</section>
    );
  const [a, b] =
    s.innings === 1
      ? [s.battingTeam, s.bowlingTeam]
      : [s.bowlingTeam, s.battingTeam];
  const result = ended
    ? "Match abandoned · No result"
    : s.completed
      ? s.innings === 1
        ? names[a] + " finish on " + s.runs
        : s.runs >= s.target
          ? names[b] + " win"
          : s.runs === s.target - 1
            ? "Match tied"
            : names[a] + " win"
      : s.target
        ? names[b] +
          " need " +
          (s.target - s.runs) +
          " from " +
          (36 - s.legalBalls) +
          " balls"
        : names[a] + " batting first · 6 overs per side";
  return (
    <section className="score-panel">
      <div className="score-top">
        <div>
          <span className="live-badge">DEMO</span>
          <span className="match-series">T6 SERIES · GAME {s.cycle}</span>
        </div>
        <span className="subtle">Innings {s.innings} of 2</span>
      </div>
      <div className="matchup">
        <div className="team">
          <div className="team-emblem ind">{a}</div>
          <div>
            <strong>{names[a]}</strong>
            <span>
              {s.firstScore == null ? "Batting" : s.firstScore + " runs"}
            </span>
          </div>
        </div>
        <div className="score-core" aria-live="polite">
          <div className="score-team">
            {s.battingTeam} · INNINGS {s.innings}
          </div>
          <div className="big-score">
            {s.runs}/{s.wickets}
          </div>
          <div className="overs-line">
            {s.overs} ov · CRR {s.runRate.toFixed(2)}
          </div>
        </div>
        <div className="team right">
          <div>
            <strong>{names[b]}</strong>
            <span>{s.innings === 2 ? "Batting" : "Bowling"}</span>
          </div>
          <div className="team-emblem aus">{b}</div>
        </div>
      </div>
      <div className="progress-track">
        <div style={{ width: (s.legalBalls / 36) * 100 + "%" }} />
      </div>
      <div className="score-bottom">
        <div className="target">{result}</div>
        <div className="last-balls">
          <span>LAST 6</span>
          <div className="ball-chips">
            {balls
              .filter((b) => b.cycle === s.cycle && b.innings === s.innings)
              .slice(0, 6)
              .reverse()
              .map((b) => (
                <Chip key={b.seq} b={b} />
              ))}
          </div>
        </div>
      </div>
    </section>
  );
}
function Card({ ball, full = false }) {
  const s = ball?.score;
  if (!s) return null;
  const names = new Set([
    ...Object.keys(s.batters),
    ...(!s.completed ? [s.striker, s.nonStriker] : []),
  ]);
  const bowler = s.bowlers[ball.bowler];
  return (
    <section className="panel">
      <Heading
        tag={full ? "INNINGS FIGURES" : "AT THE CREASE"}
        title="Scorecard"
      >
        <span className="tiny-pill">{s.extras} extras</span>
      </Heading>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {["Batter", "R", "B", "4s", "6s", "SR"].map((t) => (
                <th key={t}>{t}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[...names].map((n) => {
              const b = s.batters[n] || {
                runs: 0,
                balls: 0,
                fours: 0,
                sixes: 0,
              };
              return (
                <tr key={n}>
                  <td>
                    {n}
                    {b.out
                      ? " (out)"
                      : n === s.striker && !s.completed
                        ? " *"
                        : ""}
                  </td>
                  <td>{b.runs}</td>
                  <td>{b.balls}</td>
                  <td>{b.fours}</td>
                  <td>{b.sixes}</td>
                  <td>
                    {b.balls ? ((100 * b.runs) / b.balls).toFixed(1) : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {full ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {["Bowler", "Ov", "R", "W", "Econ"].map((t) => (
                  <th key={t}>{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(s.bowlers).map(([name, b]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td>
                    {Math.floor(b.legalBalls / 6)}.{b.legalBalls % 6}
                  </td>
                  <td>{b.runs}</td>
                  <td>{b.wickets}</td>
                  <td>
                    {b.legalBalls
                      ? ((6 * b.runs) / b.legalBalls).toFixed(2)
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bowler-row">
          Last bowler
          <b>
            {ball.bowler} · {bowler.wickets}/{bowler.runs}
          </b>
        </div>
      )}
    </section>
  );
}
function Login({ done, close }) {
  const [join, setJoin] = useState(false),
    [error, setError] = useState(""),
    ref = useRef();
  useEffect(() => {
    ref.current.showModal();
  }, []);
  async function submit(e) {
    e.preventDefault();
    try {
      done(
        await api(
          "/api/auth/" + (join ? "signup" : "login"),
          Object.fromEntries(new FormData(e.target)),
        ),
      );
    } catch (err) {
      setError(err.message);
    }
  }
  return (
    <dialog ref={ref} onCancel={close} aria-label="Fan account">
      <form className="auth-form" onSubmit={submit}>
        <div className="dialog-title">
          <h2>{join ? "Create account" : "Welcome back"}</h2>
          <button
            type="button"
            className="icon-button"
            onClick={close}
            aria-label="Close"
          >
            ×
          </button>
        </div>
        {join && (
          <label>
            Display name
            <input name="name" required maxLength="40" />
          </label>
        )}
        <label>
          Email
          <input type="email" name="email" required />
        </label>
        <label>
          Password
          <input
            type="password"
            name="password"
            required
            minLength="8"
            maxLength="128"
          />
        </label>
        <button className="button primary wide">
          {join ? "Create account" : "Sign in"}
        </button>
        <p role="alert" className="error">
          {error}
        </p>
        <button
          type="button"
          className="text-button"
          onClick={() => {
            setJoin(!join);
            setError("");
          }}
        >
          {join ? "Already a fan? Sign in" : "New here? Create an account"}
        </button>
      </form>
    </dialog>
  );
}
function Ask({ ai }) {
  const [answer, setAnswer] = useState(""),
    [q, setQ] = useState("");
  async function ask(question) {
    setQ(question);
    setAnswer("Checking match data…");
    try {
      setAnswer((await api(base + "/ask", { question })).answer);
    } catch (err) {
      setAnswer(err.message);
    }
  }
  const Voice = window.SpeechRecognition || window.webkitSpeechRecognition;
  function voice() {
    const mic = new Voice();
    mic.lang = "en-IN";
    mic.onresult = (e) => ask(e.results[0][0].transcript);
    mic.onerror = () =>
      setAnswer("Voice input unavailable. Type your question instead.");
    mic.start();
    setAnswer("Listening…");
  }
  return (
    <section className="panel ask-panel">
      <Heading
        title="Ask the match"
        tag={ai ? "AI · MATCH DATA" : "LOCAL MATCH DATA"}
      />
      <div className="suggestions">
        {["Who is the top scorer?", "Run rate?", "Last ball?"].map((x) => (
          <button key={x} onClick={() => ask(x)}>
            {x}
          </button>
        ))}
      </div>
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault();
          ask(q);
        }}
      >
        <input
          aria-label="Match question"
          required
          maxLength="500"
          value={q}
          placeholder="Ask about this game…"
          onChange={(e) => setQ(e.target.value)}
        />
        <button className="send" aria-label="Ask">
          ↗
        </button>
      </form>
      {Voice && (
        <button className="voice-button" onClick={voice}>
          Ask with voice
        </button>
      )}
      {answer && (
        <div role="status" className="answer">
          {answer}
        </div>
      )}
    </section>
  );
}
function App() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    function route() {
      setHash(location.hash);
    }
    window.addEventListener("hashchange", route);
    return () => window.removeEventListener("hashchange", route);
  }, []);
  const selected = Number(hash.match(/^#game-([0-9]+)$/)?.[1]);
  const browsing = hash === "#matches" || !!selected;
  useEffect(() => {
    if (browsing || hash === "#admin")
      window.scrollTo({ top: 0, behavior: "instant" });
    else if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash]);
  const [balls, setBalls] = useState(() => read("balls") || []),
    [online, setOnline] = useState(false),
    [session, setSession] = useState(() => read("session")),
    [login, setLogin] = useState(false),
    [ai, setAI] = useState(false),
    [board, setBoard] = useState([]),
    [chat, setChat] = useState([]),
    [pred, setPred] = useState([]),
    [pick, setPick] = useState(null),
    [filter, setFilter] = useState("All balls"),
    [error, setError] = useState(""),
    [summary, setSummary] = useState(null),
    [alertOn, setAlert] = useState(false);
  const seq = useRef(balls[0]?.seq || 0),
    notify = useRef(false),
    chatBox = useRef();
  const [control, setControl] = useState(null);
  function update(msg) {
    if (msg)
      setControl((old) => (!old || msg.revision >= old.revision ? msg : old));
  }
  const admin = session?.user?.role === "admin",
    managing = admin && hash === "#admin";
  const latest = balls[0],
    info = control?.cycle === latest?.cycle ? control : null,
    done = info?.ended || (latest?.innings === 2 && latest?.inningsEnded),
    w = info?.ended ? null : latest?.predictionWindow,
    key = (x) => x && [x.cycle, x.innings, x.over].join("-"),
    locked = pred.find((p) => key(p) === key(w)),
    choice = locked?.bucket || (pick?.id === key(w) ? pick?.bucket : null);
  useEffect(() => {
    save("balls", balls);
  }, [balls]);
  useEffect(() => {
    if (error) {
      const t = setTimeout(() => setError(""), 4500);
      return () => clearTimeout(t);
    }
  }, [error]);
  useEffect(() => {
    chatBox.current.scrollTop = chatBox.current.scrollHeight;
  }, [chat]);
  useEffect(() => {
    let active = true;
    if (session)
      api(base + "/predictions")
        .then((d) => {
          if (active) setPred(d.predictions);
        })
        .catch(() => {});
    else setPred([]);
    return () => {
      active = false;
    };
  }, [session, board]);
  function mergeChat(items) {
    setChat((old) =>
      [...new Map([...old, ...items].map((m) => [m.id, m])).values()]
        .sort((a, b) => a.id - b.id)
        .slice(-60),
    );
  }
  useEffect(() => {
    let ws,
      timer,
      stopped = false;
    function retry() {
      setOnline(false);
      clearTimeout(timer);
      if (!stopped) timer = setTimeout(connect, 1500);
    }
    async function connect() {
      try {
        const snapshot = await api(base);
        if (stopped) return;
        setAI(snapshot.aiConfigured);
        update(snapshot.control);
        if (snapshot.seq < seq.current) {
          seq.current = 0;
          setBalls([]);
        }
        if (!seq.current) seq.current = Math.max(0, snapshot.seq - 80);
        ws = new WebSocket(
          (location.protocol === "https:" ? "wss" : "ws") +
            "://" +
            location.host +
            "/ws?matchId=demo&since=" +
            seq.current,
        );
        ws.onopen = () => {
          setOnline(true);
          api(base + "/chat")
            .then((d) => mergeChat(d.messages))
            .catch(() => {});
          api(base + "/leaderboard")
            .then((d) => setBoard(d.leaderboard))
            .catch(() => {});
        };
        ws.onclose = retry;
        ws.onmessage = (e) => {
          const m = JSON.parse(e.data);
          if (m.type === "control") update(m);
          else if (m.type === "ball") {
            if (m.seq <= seq.current) return;
            if (m.seq !== seq.current + 1) {
              ws.close();
              return;
            }
            seq.current = m.seq;
            setBalls((old) => [m, ...old].slice(0, 100));
            if (m.wicket && notify.current && m.seq > snapshot.seq)
              navigator.serviceWorker?.ready
                .then((reg) =>
                  reg.showNotification("Wicket!", { body: m.commentary }),
                )
                .catch(() => {});
          } else if (m.type === "commentary")
            setBalls((old) =>
              old.map((b) =>
                b.seq === m.seq ? { ...b, commentary: m.commentary } : b,
              ),
            );
          else if (m.type === "chat") mergeChat([m.message]);
          else if (m.type === "leaderboard") setBoard(m.leaderboard);
          else if (m.type === "innings_summary") setSummary(m);
        };
      } catch {
        retry();
      }
    }
    connect();
    function offline() {
      ws?.close();
      setOnline(false);
    }
    window.addEventListener("offline", offline);
    return () => {
      stopped = true;
      clearTimeout(timer);
      ws?.close();
      window.removeEventListener("offline", offline);
    };
  }, []);
  function sign(s) {
    save("session", s);
    setSession(s);
    setLogin(false);
    setPred([]);
  }
  async function predict() {
    if (!session) return setLogin(true);
    try {
      const d = await api(base + "/predictions", { ...w, bucket: choice });
      setPred((old) => [d.prediction, ...old]);
    } catch (e) {
      setError(e.message);
    }
  }
  async function post(e) {
    e.preventDefault();
    if (!session) return setLogin(true);
    const input = e.target.elements.message;
    try {
      const d = await api(base + "/chat", { text: input.value });
      mergeChat([d.message]);
      input.value = "";
    } catch (err) {
      setError(err.message);
    }
  }
  async function alerts() {
    if (!window.Notification || !navigator.serviceWorker)
      return setError("Alerts need a supported secure browser.");
    notify.current =
      !alertOn && (await Notification.requestPermission()) === "granted";
    setAlert(notify.current);
    if (!notify.current && !alertOn) setError("Notifications are disabled.");
  }
  const gameChat = chat.filter((m) => m.cycle === latest?.cycle);
  const shown = balls
    .filter((b) => b.cycle === latest?.cycle)
    .filter(
      (b) =>
        filter === "All balls" ||
        (filter === "Wickets" ? b.wicket : ["4", "6"].includes(b.mark)),
    );
  return (
    <>
      <header className="header">
        <div className="nav-inner">
          <a className="brand" href="#match">
            <span className="logo-mark">K</span>
            <span>
              krikbuzz<span className="brand-accent">live</span>
            </span>
          </a>
          <nav>
            {[
              ["match", "Match centre"],
              ["matches", "Matches"],
              ["predictions", "Predict"],
              ["leaderboard", "Leaderboard"],
              ["community", "Community"],
              ["ask", "Ask"],
              ...(admin ? [["admin", "Admin"]] : []),
            ].map(([id, label]) => {
              const active =
                (browsing ? "#matches" : hash || "#match") === "#" + id;
              return (
                <a
                  key={id}
                  href={"#" + id}
                  aria-current={active ? "page" : undefined}
                  className={active ? "nav-active" : ""}
                >
                  {label}
                </a>
              );
            })}
          </nav>{" "}
          <div className="nav-right">
            <span className={"connection " + (online ? "online" : "offline")}>
              <i />
              {online
                ? done
                  ? "Connected"
                  : info?.pause && !info.pause.queued
                    ? "Paused"
                    : "Live"
                : "Reconnecting"}
            </span>
            <button
              className="button secondary"
              onClick={() => (session ? sign(null) : setLogin(true))}
            >
              {session ? session.user.name + " · Sign out" : "Sign in"}
            </button>
          </div>
        </div>
      </header>
      {browsing && (
        <Schedule
          control={control}
          {...{ api, latest, selected, Card, Chip, balls }}
        />
      )}
      {managing && <Admin {...{ api, latest, info, update, names, online }} />}
      <main className="shell" id="match" hidden={browsing || managing}>
        <div className="page-head">
          <div>
            <div className="eyebrow">
              {online
                ? done
                  ? "MATCH ENDED"
                  : info?.pause && !info.pause.queued
                    ? "PLAY PAUSED"
                    : "LIVE CRICKET"
                : balls.length
                  ? "CACHED SCORE · RECONNECTING"
                  : "CONNECTING"}
            </div>
            <h1>Match centre</h1>
          </div>
          <div className="demo-tag">
            SIMULATED MATCH
            <small>
              {latest
                ? (latest.innings === 1
                    ? [latest.score.battingTeam, latest.score.bowlingTeam]
                    : [latest.score.bowlingTeam, latest.score.battingTeam]
                  )
                    .map((c) => names[c])
                    .join(" vs ")
                : "T6 series"}
            </small>
          </div>
        </div>
        <Score balls={balls} ended={info?.ended} />
        <Notice info={info} done={done} />
        {latest && (
          <a className="back" href={"#game-" + latest.cycle}>
            View both innings &amp; ball-by-ball →
          </a>
        )}
        <div className="mobile-links">
          <a href="#predictions">Predict</a>
          <a href="#ask">Ask the match</a>
          <a href="#community">Fan chat</a>
        </div>
        <div className="layout">
          <div className="main-col">
            <Card ball={latest} />
            <section className="panel feed-panel">
              <Heading tag="PLAY BY PLAY" title="Ball-by-ball">
                <button
                  className="button secondary"
                  aria-pressed={alertOn}
                  onClick={alerts}
                >
                  {alertOn ? "Alerts on" : "Wicket alerts"}
                </button>
              </Heading>
              <div className="filter-tabs">
                {["All balls", "Boundaries", "Wickets"].map((f) => (
                  <button
                    key={f}
                    className={"filter " + (f === filter ? "active" : "")}
                    onClick={() => setFilter(f)}
                  >
                    {f}
                  </button>
                ))}
              </div>
              {summary && summary.cycle === latest?.cycle && (
                <div className="summary">
                  <b>
                    Game {summary.cycle} · Innings {summary.innings}
                  </b>
                  <ul>
                    {summary.highlights.map((h) => (
                      <li key={h}>{h}</li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="feed">
                {shown.length ? (
                  shown.map((b) => (
                    <article className="feed-row" key={b.seq}>
                      <span className="feed-over">{b.overLabel}</span>
                      <Chip b={b} />
                      <div className="feed-copy">
                        <strong>{b.commentary}</strong>
                        <small>
                          {b.score.battingTeam} {b.score.runs}/{b.score.wickets}{" "}
                          · Game {b.cycle} · #{b.seq}
                        </small>
                      </div>
                    </article>
                  ))
                ) : (
                  <p className="empty">No matching deliveries yet.</p>
                )}
              </div>
            </section>
          </div>
          <aside className="side-col">
            <section id="predictions" className="panel">
              <Heading tag="PLAY ALONG" title="Predict the next over" />
              <div className="prediction-meta">
                {w
                  ? "Game " +
                    w.cycle +
                    " · Innings " +
                    w.innings +
                    " · Over " +
                    w.over
                  : "Waiting for score"}
                <span className="open-tag">
                  {!w
                    ? "CLOSED"
                    : locked
                      ? "LOCKED"
                      : online
                        ? "OPEN"
                        : "OFFLINE"}
                </span>
              </div>
              <p>How many runs will the batting team score?</p>
              <div className="buckets">
                {["0-5", "6-10", "11+"].map((b, i) => (
                  <button
                    key={b}
                    disabled={!!locked}
                    className={choice === b ? "selected" : ""}
                    aria-pressed={choice === b}
                    onClick={() => setPick({ id: key(w), bucket: b })}
                  >
                    <b>{b}</b>
                    <span>{["Quiet", "Steady", "Big over"][i]}</span>
                  </button>
                ))}
              </div>
              <button
                className="button primary wide"
                disabled={!w || !online || !choice || !!locked}
                onClick={predict}
              >
                {locked
                  ? "Prediction locked"
                  : session
                    ? "Lock prediction"
                    : "Sign in to predict"}
              </button>
              <div className="point-rule">
                <span>
                  Correct <b>+10 pts</b>
                </span>
                <span>
                  Adjacent <b>+3 pts</b>
                </span>
              </div>
            </section>
            <section id="leaderboard" className="panel">
              <Heading title="Leaderboard" tag="SERIES RANKINGS" />
              <div className="leader-list">
                {board.length ? (
                  board.map((p) => (
                    <div className="leader-entry" key={p.userId}>
                      <span className="rank">#{p.rank}</span>
                      <span className="avatar">{p.name.slice(0, 2)}</span>
                      <strong>{p.name}</strong>
                      <span className="points">{p.points} pts</span>
                    </div>
                  ))
                ) : (
                  <p>Make the first prediction to join.</p>
                )}
              </div>
            </section>
            <div id="ask">
              <Ask key={latest?.cycle} ai={ai} />
            </div>
            <section className="panel" id="community">
              <Heading title="Fan chat" tag="THE STANDS" />
              <div className="messages" role="log" ref={chatBox}>
                {gameChat.length ? (
                  gameChat.map((m) => (
                    <div className="chat-line" key={m.id}>
                      <span className="avatar">{m.name.slice(0, 2)}</span>
                      <div>
                        <strong>{m.name}</strong>
                        <time>
                          {new Date(m.createdAt).toLocaleTimeString()}
                        </time>
                        <p>{m.text}</p>
                      </div>
                    </div>
                  ))
                ) : (
                  <p>Start the conversation.</p>
                )}
              </div>
              <form className="inline-form" onSubmit={post}>
                <input
                  name="message"
                  aria-label="Message"
                  maxLength="300"
                  required
                  placeholder="Say something…"
                />
                <button className="send" aria-label="Send">
                  ➤
                </button>
              </form>
              <div className="status-text">
                Moderated · 5 messages per 10 seconds
              </div>
            </section>
            {session?.user.role === "admin" && (
              <button
                className="button secondary"
                onClick={() =>
                  api(base + "/simulate", {}).catch((e) => setError(e.message))
                }
              >
                Simulate delivery
              </button>
            )}
          </aside>
        </div>
      </main>
      {login && <Login done={sign} close={() => setLogin(false)} />}
      {error && (
        <div role="alert" className="toast">
          {error}
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
if ("serviceWorker" in navigator)
  navigator.serviceWorker.register("/sw.js").catch(() => {});
