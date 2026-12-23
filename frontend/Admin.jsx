import React, { useState, useEffect } from "react";
const format = (t) =>
  new Date(t).toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "medium",
    timeZone: "Asia/Kolkata",
  }) + " IST";
export function Notice({ info, done = false, history = false }) {
  const p = info?.pause,
    next = info?.plans?.[info.cycle + 1]?.start;
  if (!info) return null;
  return (
    <>
      {(p || info.notice || (done && next)) && (
        <aside className="announcement" role="status">
          <b>
            {info.ended
              ? "No result"
              : p
                ? p.queued
                  ? p.targetOver
                    ? "Break after over " + p.targetOver
                    : "Break after this over"
                  : "Play paused"
                : "Match update"}
          </b>
          {p && (
            <span>
              {p.message} ·{" "}
              {p.queued
                ? p.seconds
                  ? p.seconds + " seconds"
                  : "Until resumed"
                : p.until
                  ? "Play resumes at " + format(p.until)
                  : "Until further notice"}
            </span>
          )}
          {info.notice !== p?.message && info.notice && (
            <span>{info.notice}</span>
          )}
          {done && next && (
            <span>Next game starts no earlier than {format(next)}</span>
          )}
        </aside>
      )}
      {history && info.history?.length > 0 && (
        <details className="match-log" open>
          <summary>Match notices</summary>
          {info.history.map((n, i) => (
            <p key={i}>
              <b>
                Innings {n.innings} · {n.over} ov
              </b>{" "}
              — {n.text}
            </p>
          ))}
        </details>
      )}
    </>
  );
}
export function Admin({ api, latest, info, update, names, online }) {
  const [kind, setKind] = useState("Drinks break"),
    [note, setNote] = useState(""),
    [seconds, duration] = useState(60),
    [when, queue] = useState("over"),
    [status, setStatus] = useState(""),
    [busy, setBusy] = useState(false),
    [games, list] = useState([]),
    [slot, select] = useState(null),
    [a, first] = useState("IND"),
    [b, second] = useState("ENG"),
    [start, time] = useState("");
  const queued = when !== "now";
  useEffect(() => queue("over"), [latest?.cycle, latest?.innings]);
  const cycle = latest?.cycle,
    p = info?.pause,
    done = info?.ended || (latest?.innings === 2 && latest?.inningsEnded);
  useEffect(() => {
    let alive = true;
    api("/api/matches/demo/fixtures")
      .then((d) => {
        if (alive) list(d.upcoming);
      })
      .catch(() => {
        if (alive) setStatus("Couldn't load fixtures. Reopen Admin to retry.");
      });
    return () => (alive = false);
  }, [cycle, info?.revision]);
  useEffect(() => {
    setNote("");
    select(null);
  }, [cycle]);
  function choose(id) {
    select(id);
    const game = games.find((g) => g.cycle === id);
    if (!game) return;
    first(game.teams[0]);
    second(game.teams[1]);
    const t = info?.plans?.[id]?.start;
    time(
      t ? new Date(Date.parse(t) + 19800000).toISOString().slice(0, 16) : "",
    );
  }
  async function run(action, data = {}, success = "Saved") {
    setBusy(true);
    setStatus("");
    try {
      const result = await api("/api/matches/demo/control", {
        action,
        cycle,
        ...data,
      });
      update(result);
      setStatus(success);
      if (["reset", "schedule"].includes(action)) select(null);
      else setNote("");
    } catch (e) {
      setStatus(e.message);
    } finally {
      setBusy(false);
    }
  }
  const message = note.trim();
  const team = (label, value, set) => (
    <label>
      {label}
      <select value={value} onChange={(e) => set(e.target.value)}>
        {Object.entries(names).map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <main className="shell ops">
      <div className="eyebrow">ADMIN · T6 SERIES</div>
      <h1>Match controls</h1>
      <a href="#match" className="back">
        ← Match centre
      </a>
      <div role="status" className="ops-status">
        {!online ? "Reconnecting…" : busy ? "Saving…" : status}
      </div>
      <div className="ops-grid">
        <section className="panel">
          <div className="eyebrow">
            Game {cycle} ·{" "}
            {done ? "Finished" : p && !p.queued ? "Paused" : "Live"}
          </div>
          {latest && (
            <h2>
              {latest.score.battingTeam} {latest.score.runs}/
              {latest.score.wickets} · {latest.score.overs} ov vs{" "}
              {latest.score.bowlingTeam}
            </h2>
          )}
          <Notice info={info} done={done} />
          <fieldset disabled={busy || !online || !latest || done}>
            <label>
              Public message
              <input
                maxLength="150"
                placeholder="e.g. Pitch inspection at 4 pm"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
            <div className="op-row">
              <button
                className="button secondary"
                disabled={!message}
                onClick={() => run("notice", { message }, "Notice published")}
              >
                Post notice
              </button>
              <button
                className="button secondary"
                onClick={() => run("notice", {}, "Notice removed")}
              >
                Clear notice
              </button>
            </div>
            <h3>Break in play</h3>
            {p ? (
              <button
                className="button primary"
                onClick={() =>
                  run(
                    "resume",
                    {},
                    p.queued ? "Break cancelled" : "Play resumed",
                  )
                }
              >
                {p.queued ? "Cancel break" : "Resume now"}
              </button>
            ) : (
              <>
                <div className="op-row">
                  <label>
                    Reason
                    <select
                      value={kind}
                      onChange={(e) => setKind(e.target.value)}
                    >
                      {[
                        "Drinks break",
                        "Rain delay",
                        "Tea break",
                        "Lunch break",
                        "Injury timeout",
                        "Other",
                      ].map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Duration
                    <select
                      value={seconds}
                      onChange={(e) => duration(+e.target.value)}
                    >
                      {[15, 30, 60, 120, 300, 600, 900, 1800, 0].map((v) => (
                        <option key={v} value={v}>
                          {v === 0
                            ? "Until resumed"
                            : v < 60
                              ? v + " seconds"
                              : v / 60 + " min"}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <label>
                  Pause
                  <select value={when} onChange={(e) => queue(e.target.value)}>
                    <option value="over">At the end of this over</option>
                    <option value="now">Immediately</option>
                    {[1, 2, 3, 4, 5, 6]
                      .filter(
                        (n) =>
                          n * 6 > (latest?.score.legalBalls || 0) &&
                          !(n === 6 && latest?.innings === 2),
                      )
                      .map((n) => (
                        <option key={n} value={n}>
                          After over {n} · innings {latest?.innings}
                        </option>
                      ))}
                  </select>
                </label>
                <button
                  className="button primary"
                  onClick={() =>
                    run(
                      "pause",
                      {
                        seconds,
                        afterOver: queued,
                        targetOver: Number(when) || null,
                        innings: latest.innings,
                        message: kind + (message ? " · " + message : ""),
                      },
                      "Break saved",
                    )
                  }
                >
                  {queued ? "Schedule break" : "Pause now"}
                </button>
              </>
            )}
            <hr />
            <p>
              Ending this game saves the score as no result. Pending predictions
              are void.
            </p>
            <button
              className="button danger"
              onClick={() => {
                if (
                  window.confirm(
                    "End game " + cycle + " permanently with no result?",
                  )
                )
                  run("end", { message }, "Game " + cycle + " ended");
              }}
            >
              End match
            </button>
          </fieldset>
        </section>
        <section className="panel">
          <div className="eyebrow">UPCOMING</div>
          <h2>Schedule a match</h2>
          <p>Choose a slot in the next six games. Games run one at a time.</p>
          <fieldset disabled={busy || !online}>
            <label>
              Fixture
              <select
                value={slot || ""}
                onChange={(e) => choose(+e.target.value)}
              >
                <option value="">Choose game</option>
                {games.map((g) => (
                  <option key={g.cycle} value={g.cycle}>
                    Game {g.cycle} · {g.teams.join(" vs ")}
                    {info?.plans?.[g.cycle] ? " (edited)" : ""}
                  </option>
                ))}
              </select>
            </label>
            <div className="op-row">
              {team("Batting first", a, first)}
              {team("Batting second", b, second)}
            </div>
            <label>
              Earliest start in IST (optional)
              <input
                type="datetime-local"
                value={start}
                onChange={(e) => time(e.target.value)}
              />
            </label>
            <p>
              Leave blank for continuous play. A future time holds the entire
              series until that time if the previous match ends early.
            </p>
            <div className="op-row">
              <button
                className="button primary"
                disabled={!slot || a === b}
                onClick={() =>
                  run(
                    "schedule",
                    {
                      cycle: slot,
                      teams: [a, b],
                      start: start ? start + "+05:30" : null,
                    },
                    "Game " + slot + " scheduled",
                  )
                }
              >
                Save fixture
              </button>
              <button
                className="button secondary"
                disabled={!slot || !info?.plans?.[slot]}
                onClick={() =>
                  run("reset", { cycle: slot }, "Automatic fixture restored")
                }
              >
                Reset slot
              </button>
            </div>
          </fieldset>
          <a className="back" href="#matches">
            View schedule →
          </a>
        </section>
      </div>
    </main>
  );
}
