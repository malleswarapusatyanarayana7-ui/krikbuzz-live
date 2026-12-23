import { Notice } from "./Admin.jsx";
import React, { useState, useEffect } from "react";
const route = "/api/matches/demo/fixtures";
const date = (t) =>
  new Date(t).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }) + " IST";
export const names = {
  IND: "India",
  AUS: "Australia",
  ENG: "England",
  NZ: "New Zealand",
  SA: "South Africa",
  PAK: "Pakistan",
  WI: "West Indies",
  SL: "Sri Lanka",
};
const colors = {
  IND: "#70b6ff",
  AUS: "#f5cd6b",
  ENG: "#fa9095",
  NZ: "#d0d9e9",
  SA: "#6bd4a8",
  PAK: "#98dc65",
  WI: "#ec9cc0",
  SL: "#b0a3ff",
};
function result(s) {
  if (!s) return "Yet to play";
  if (s.innings === 1) return s.battingTeam + " batting first";
  if (!s.completed)
    return (
      s.battingTeam +
      " need " +
      (s.target - s.runs) +
      " from " +
      (36 - s.legalBalls) +
      " balls"
    );
  if (s.runs === s.firstScore) return "Match tied";
  return s.runs > s.firstScore
    ? s.battingTeam +
        " won by " +
        (10 - s.wickets) +
        " wicket" +
        (s.wickets === 9 ? "" : "s")
    : s.bowlingTeam +
        " won by " +
        (s.firstScore - s.runs) +
        " run" +
        (s.firstScore - s.runs === 1 ? "" : "s");
}
function Tile({ game }) {
  const s = game.score;
  return (
    <a href={"#game-" + game.cycle} className={"fixture " + game.status}>
      <div className="fixture-top">
        <span>Game {game.cycle} · T6</span>
        <b>{game.status}</b>
      </div>
      {game.teams.map((code) => (
        <div className="fixture-team" key={code}>
          <span style={{ color: colors[code] }}>{code}</span>
          <strong>{names[code]}</strong>
          <b>
            {s?.battingTeam === code
              ? s.runs + "/" + s.wickets
              : (s?.firstScore ?? "—")}
          </b>
        </div>
      ))}
      <div className="fixture-bottom">
        {game.status === "upcoming"
          ? "Est. " + date(game.start)
          : game.control?.ended
            ? "Abandoned · No result"
            : game.control?.pause && !game.control.pause.queued
              ? game.control.pause.message
              : result(s)}{" "}
        <span>→</span>
      </div>
    </a>
  );
}
export function Schedule({
  control,
  api,
  latest,
  selected,
  Card,
  Chip,
  balls,
}) {
  const [data, setData] = useState(null),
    [older, setOlder] = useState([]),
    [error, setError] = useState(""),
    [tab, setTab] = useState("All"),
    [loading, setLoading] = useState(false);
  useEffect(() => {
    let active = true;
    function refresh() {
      api(route)
        .then((d) => {
          if (active) {
            setData(d);
            setError("");
          }
        })
        .catch(() => {
          if (active) setError("Unable to refresh fixtures. Reconnecting…");
        });
    }
    refresh();
    const timer = setInterval(refresh, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [
    control?.revision,
    latest?.cycle,
    latest?.inningsEnded && latest?.innings === 2,
  ]);
  async function more() {
    setLoading(true);
    try {
      const d = await api(route + "?before=" + games.at(-1).cycle);
      setOlder((old) => [...old, d]);
    } catch {
      setError("Could not load older games. Please retry.");
    } finally {
      setLoading(false);
    }
  }
  if (!data)
    return (
      <main className="shell" role="status">
        {error || "Loading matches…"}
      </main>
    );
  const games = [
    ...new Map(
      [...older.flatMap((d) => d.games), ...data.games].map((g) => [
        g.cycle,
        g,
      ]),
    ).values(),
  ]
    .sort((a, b) => b.cycle - a.cycle)
    .map((g) =>
      g.cycle === latest?.cycle
        ? {
            ...g,
            score: latest.score,
            control: control?.cycle === g.cycle ? control : g.control,
            status:
              g.control?.ended ||
              (control?.cycle === g.cycle && control.ended) ||
              (latest.innings === 2 && latest.inningsEnded)
                ? "completed"
                : "live",
          }
        : g,
    );
  const list = [...games, ...data.upcoming],
    game = list.find((g) => g.cycle === selected);
  if (selected)
    return (
      <Detail key={selected} {...{ api, game, selected, Card, Chip, balls }} />
    );
  return (
    <main className="shell schedule">
      <div className="page-head">
        <div>
          <div className="eyebrow">SIMULATED T6 SERIES</div>
          <h1>Matches</h1>
          <p>Times in IST · Each game begins when the previous game ends.</p>
        </div>
      </div>
      <div className="filter-tabs">
        {["All", "Live", "Upcoming", "Completed"].map((t) => (
          <button
            key={t}
            className={"filter " + (t === tab ? "active" : "")}
            aria-pressed={t === tab}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>
      {error && <p role="status">{error}</p>}
      {["Live", "Upcoming", "Completed"]
        .filter((t) => tab === "All" || tab === t)
        .map((t) => {
          const group = list.filter((g) => g.status === t.toLowerCase());
          return (
            <section key={t}>
              <h2>
                {t === "Live"
                  ? "Live now"
                  : t === "Upcoming"
                    ? "Up next"
                    : "Results"}
              </h2>
              <div className="fixture-grid">
                {group.map((g) => (
                  <Tile key={g.cycle} game={g} />
                ))}
              </div>
              {!group.length && (
                <p className="subtle">
                  {t === "Completed"
                    ? "Results appear after the first game ends."
                    : "No matches in this section right now."}
                </p>
              )}
              {t === "Completed" && (older.at(-1) || data).more && (
                <button
                  className="button secondary"
                  onClick={more}
                  disabled={loading}
                >
                  {loading ? "Loading…" : "Earlier results"}
                </button>
              )}
            </section>
          );
        })}
    </main>
  );
}
function Detail({ api, game, selected, Card, Chip, balls }) {
  const [record, setRecord] = useState(null),
    [error, setError] = useState("");
  const current = balls.filter((b) => b.cycle === selected);
  const future = game?.status === "upcoming" && !current.length;
  useEffect(() => {
    if (future) return;
    let active = true;
    api(route + "/" + selected)
      .then((d) => {
        if (active) {
          setRecord(d);
          setError("");
        }
      })
      .catch(() => {
        if (active)
          setError("Game unavailable. Return to Matches and try again.");
      });
    return () => {
      active = false;
    };
  }, [selected, future, game?.status, balls[0]?.cycle]);
  const saved = record?.balls || [];
  const ordered = [
    ...new Map(
      [
        ...current,
        ...saved.filter(
          (b) =>
            b.commentaryStatus !== "pending" ||
            !current.some((c) => c.seq === b.seq),
        ),
      ].map((b) => [b.seq, b]),
    ).values(),
  ].sort((a, b) => a.seq - b.seq);
  const s = ordered.at(-1)?.score,
    teams = game?.teams || record?.teams;
  return (
    <main className="shell schedule">
      <a className="back" href="#matches">
        ← All matches
      </a>
      {teams && (
        <>
          <div className="page-head">
            <div>
              <div className="eyebrow">T6 · GAME {selected} · SIMULATION</div>
              <h1>{teams.map((c) => names[c]).join(" vs ")}</h1>
              <p>
                {future
                  ? "Estimated start · " + date(game.start)
                  : s
                    ? ((game || record)?.control?.ended
                        ? "No result"
                        : result(s)) +
                      " · " +
                      date((record || game).start)
                    : "Loading scorecard…"}
              </p>
            </div>
          </div>
          {future ? (
            <section className="panel">
              Scheduled after game {selected - 1}. Scorecards and commentary
              will appear here at the first delivery.
            </section>
          ) : (
            <>
              {game?.status === "live" && (
                <a className="back" href="#match">
                  Go to live match centre →
                </a>
              )}
              <Notice
                info={game?.control || record?.control}
                done={game?.status === "completed"}
                history
              />
              <Innings {...{ ordered, Card, Chip, teams }} />
            </>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </main>
  );
}
export function Innings({ ordered, Card, Chip, teams }) {
  const [filter, setFilter] = useState("All balls");
  return (
    <div className="innings">
      <div className="filter-tabs">
        {["All balls", "Boundaries", "Wickets"].map((f) => (
          <button
            key={f}
            className={"filter " + (filter === f ? "active" : "")}
            aria-pressed={filter === f}
            onClick={() => setFilter(f)}
          >
            {f}
          </button>
        ))}
      </div>
      {[1, 2].map((i) => {
        const rows = ordered.filter((b) => b.innings === i),
          last = rows.at(-1),
          s = last?.score;
        return (
          <section className="innings-section" key={i}>
            <div className="innings-title">
              <h2>
                {i === 1 ? "1st" : "2nd"} innings · {names[teams[i - 1]]}
              </h2>
              <b>
                {s
                  ? s.runs + "/" + s.wickets + " (" + s.overs + " ov)"
                  : "Yet to bat"}
              </b>
            </div>
            {s && (
              <>
                <Card ball={last} full />
                <section className="panel overs">
                  <h3>Ball-by-ball</h3>
                  {Array.from(new Set(rows.map((b) => b.over))).map((over) => {
                    const group = rows.filter((b) => b.over === over),
                      end = group.at(-1),
                      shown = group.filter(
                        (b) =>
                          filter === "All balls" ||
                          (filter === "Wickets"
                            ? b.wicket
                            : ["4", "6"].includes(b.mark)),
                      );
                    if (!shown.length) return null;
                    return (
                      <details key={over} open>
                        <summary>
                          Over {over} · {end.overRuns} runs{" "}
                          <span>
                            {end.score.runs}/{end.score.wickets}
                          </span>
                        </summary>
                        {shown.map((b) => (
                          <article className="feed-row" key={b.seq}>
                            <span className="feed-over">{b.overLabel}</span>
                            <Chip b={b} />
                            <div className="feed-copy">
                              <strong>{b.commentary}</strong>
                              <small>
                                {b.bowler} to {b.batter} · {b.score.battingTeam}{" "}
                                {b.score.runs}/{b.score.wickets}
                              </small>
                            </div>
                          </article>
                        ))}
                      </details>
                    );
                  })}
                  {filter !== "All balls" &&
                    !rows.some((b) =>
                      filter === "Wickets"
                        ? b.wicket
                        : ["4", "6"].includes(b.mark),
                    ) && <p>No matching deliveries.</p>}
                </section>
              </>
            )}
          </section>
        );
      })}
    </div>
  );
}
