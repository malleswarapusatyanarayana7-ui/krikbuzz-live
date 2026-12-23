# Krikbuzz Live | React + FastAPI

This edition includes React 19, FastAPI, PostgreSQL, native WebSockets and Redis Pub/Sub. Two API replicas serve the same match through Nginx. This is a fresh PostgreSQL demo. No previous local accounts or game data are imported.

## Windows quick start

1. Install Docker Desktop with Linux containers and start it. Extract the ZIP.
2. Open the extracted krikbuzz-react folder in VS Code. Double-click start_windows.bat, or run the following in PowerShell from that folder.

```powershell
Copy-Item .env.example .env
docker compose up --build -d --wait
Start-Process http://localhost:8000
```

Copy the example only on first setup. Open http://localhost:8000/api/health to check the API. Sign up as a fan and test a prediction. Connect a second browser to see live updates.

```powershell
docker compose ps
docker compose logs --tail 50 api1 api2
docker compose exec api1 python -m unittest discover -s tests -v
docker compose down
```

Stopping the stack keeps the PostgreSQL volume. The demo database credentials in compose.yaml are intended for local use. Change them before public deployment. Only Nginx publishes a host port. Set admin and provider secrets in .env, then run docker compose up -d to apply the changes. The Compose network uses its own internal database and Redis addresses.

## Native development

For a local Python setup, start PostgreSQL and Redis independently, create a dedicated database owned by your application role, and edit DATABASE_URL and REDIS_URL in .env. The server creates its tables automatically. Use Python 3.11+ and Node.js 22+.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.\.venv\Scripts\python.exe run.py
```

The React source is frontend/main.jsx. The build writes static/app.js, which is included for convenience. Rebuild after React edits. Open a separate terminal for tests.

### Configure AI (important for the interview)

The application runs with immediate, deterministic commentary, stored-data answers, and a basic profanity filter even without a key. To demonstrate M5 and M6 using a real LLM, obtain an API key from an OpenAI-compatible provider (Groq, OpenRouter, or OpenAI), then edit **.env**:

```dotenv
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=llama-3.3-70b-versatile
LLM_API_KEY=YOUR_ACTUAL_KEY
```

Choose a model that is available in your provider account; the example model is configurable. For OpenRouter set the base URL to `https://openrouter.ai/api/v1` and select an available provider model. For OpenAI use `https://api.openai.com/v1` and an available model. Restart the app after setting variables. Never share or commit the API key or real .env file.

When configured, the model selects one of two verified ball-specific commentary lines; it can rephrase by choosing among these vetted options, but it cannot invent a statistic. It also classifies questions into predefined data queries, selects innings highlights from verified facts, and moderates fan messages. Commentary generation is always asynchronous: the ball is committed and broadcast with a factual fallback immediately, and a later commentary event may update its line. If the model fails, the fallback remains. For configured moderation, invalid or unavailable model responses fail closed with HTTP 503; locally detected abuse returns HTTP 422. Without an API key the UI explicitly labels the local grounded mode. **Real provider calls were not tested in the development environment because no key was available.** Verify the provider before your interview.

### Admin access

Before the first launch, set these in .env:

```dotenv
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=choose-a-strong-unique-password
```

The server creates the initial admin only when configured; ordinary signup always creates a fan and ignores attempted role escalation. Use a new email rather than one already registered as a fan. Admin login reveals a "Simulate delivery" button. Fans cannot invoke that endpoint. No default admin credentials are shipped. The database also contains a randomly generated signing secret unless you configure JWT_SECRET.

## Architecture

```text
React browser  ─── HTTP and native WebSocket ───  Nginx
                                               /     \
                                       FastAPI 1     FastAPI 2
                                            |           |
                                            +-----+-----+
                                                  |
                                  PostgreSQL and Redis Pub/Sub
```

- React hooks render the latest delivery, scorecard, rankings and chat. New clients bootstrap the most recent 80 balls. Reconnecting clients send their last sequence and consume the ordered replay. The UI retains 100 recent deliveries.
- Each FastAPI process starts a contender for a PostgreSQL session advisory lock. Only the lock holder runs scheduled deliveries. A surviving contender can take over after the leader disconnects.
- PostgreSQL stores all deliveries and users. Both simulation and prediction insertion lock the same match state row. A composite unique constraint prevents duplicate picks. The scoreboard and prediction settlement commit before publication.
- Redis distributes committed events to each process. Each hub has independent socket queues. Sequence checks and a half-second database catch-up loop recover missed ball notifications. A Redis Lua script enforces a shared rolling chat limit. The Redis channel carries transient notifications. Chat history and rankings can be refreshed from PostgreSQL.
- The current implementation uses synchronous PostgreSQL calls in the event loop and one connection per instance. For large fan counts use an asynchronous connection pool, indexed replay batches and bounded publication queues. Chat and leaderboard updates can be delayed or missed during an outage. Only deliveries have ordered replay.

- **Auth:** salted PBKDF2-SHA256 (260,000 rounds), signed expiring bearer tokens, server-side roles, login/signup IP rate limit. Use HTTPS in production. Browser bearer tokens are stored locally for this demo; production should consider more robust token/session handling.
- **Simulation:** fictional players, India vs Australia demo, 6 overs per innings. Simulator starts immediately, loops forever through two innings and into a new game, and consumes a legal delivery only for valid balls. Wides/no-balls add runs but not legal balls; no-ball free-hit prevents ordinary dismissal; batter/bowler stats, strike rotation, wickets, target and run rate are calculated by pure domain functions. This is a simplified simulator, not a complete cricket rules engine (no run-outs, byes, leg-byes, DLS, super overs, or detailed dismissal types).
- **Predictions:** one row per user + game cycle + innings + over. Over numbers are **1-based**. Fans can predict the upcoming unstarted over while the preceding over plays; after the first delivery (including an illegal delivery) it is locked. The current active prediction window is provided by the match API and each ball. If the last over is playing, the next innings/game's first over may open. Predictions settle atomically at over or innings end, with actual runs including extras; skipped predictions are void (0 points). Buckets adjacent to actual earn 3; exact earns 10. Leaderboard is cumulative across demo games.
- **Chat:** per-match real-time public messages. Posting needs a bearer token. Accepted and rejected attempts count towards 5 requests per 10 seconds per account. Chat and rate-limit decisions are server-side; the rolling limit is shared across instances through Redis. React escapes chat text when rendering messages.
- **LLM:** see configuration above. Numbers in returned answers come from computed score state / recorded deliveries. The model produces only a validated intent or template selection. Unknown questions refuse instead of hallucinating.

## Required API contract

Interactive API docs: http://localhost:8000/docs (Swagger UI may require internet for its assets). REST and WebSocket work without the docs.

| Method | Path | Access / response |
|---|---|---|
| GET | /api/health | Public; {"status":"ok"} |
| POST | /api/auth/signup | {email,password,name}; {token,user}; fan only |
| POST | /api/auth/login | {email,password}; {token,user} |
| GET | /api/matches | Public; {matches:[...]} |
| GET | /api/matches/demo | Public; current score, seq, predictionWindow |
| GET | /api/matches/demo/balls?since=0 | Public; {balls:[...]} ordered by seq strictly greater than since |
| WS | /ws?matchId=demo&since=0 | Public; replay then live events |
| POST | /api/matches/demo/predictions | Bearer; {innings,over,bucket,cycle?}; 409 locked/duplicate |
| GET | /api/matches/demo/predictions | Bearer; own recent predictions |
| GET | /api/matches/demo/leaderboard | Public; {leaderboard:[...]} |
| GET | /api/matches/demo/chat | Public; {messages:[...]} |
| POST | /api/matches/demo/chat | Bearer; {text}; 422 blocked, 429 limited |
| POST | /api/matches/demo/ask | Public; {question}; {answer:"..."} |
| POST | /api/matches/demo/simulate | Admin bearer; {ball:{...}} |

WebSocket messages: `type: "ball"` includes seq, cycle, innings, over, ball, legal, batter, bowler, runs, batRuns, extras, wicket, timestamp, commentary, commentaryStatus, score and predictionWindow. Other types are `commentary` (same seq, not another delivery), `chat`, `leaderboard`, and `innings_summary` (three verified factual highlights, optionally selected by the LLM).

Sample request (PowerShell):

```powershell
Invoke-RestMethod http://localhost:8000/api/health
$fan = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/auth/signup -ContentType application/json -Body '{"email":"fan@example.com","password":"DemoPassword123","name":"Demo Fan"}'
$headers = @{ Authorization = "Bearer $($fan.token)" }
$match = Invoke-RestMethod http://localhost:8000/api/matches/demo
$window = $match.predictionWindow
$prediction = @{cycle=$window.cycle; innings=$window.innings; over=$window.over; bucket="6-10"} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/matches/demo/predictions -Headers $headers -ContentType application/json -Body $prediction
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/matches/demo/ask -ContentType application/json -Body '{"question":"Who is the top scorer?"}'
```

If the over starts before the prediction reaches the server, fetch the match again and predict the new window. This is expected locking behavior.

## Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

or on Linux/macOS after activation:

```bash
python -m unittest discover -s tests -v
```

The integration suite creates a temporary PostgreSQL schema and a separate Redis channel prefix, starts two FastAPI processes and connects 25 WebSocket clients to each. The PostgreSQL role needs permission to create a schema. The test checks HTTP endpoints, scoring, server roles, chat limits, moderation, grounded answers, three consecutive broadcasts and replay. See TEST_RESULTS.txt for measurements.

## Deployment and limitations

The Dockerfile builds React with esbuild, then serves its static assets from FastAPI. Compose runs the two API containers, Nginx, PostgreSQL and Redis. Use a host that supports always-on processes, HTTPS, WebSocket upgrades and persistent PostgreSQL storage. Set your production credentials and HTTPS termination before sharing the URL. No public server is provisioned.

The default demo shows data-grounded fallback commentary and answers. Configured AI chooses verified commentary variants, three innings highlights and question intents. Browser notifications need permission and an open page. Voice input depends on browser support. The service worker caches the interface and the browser stores recent score data. Docker and live provider calls were unavailable during testing. The processes were tested directly using local PostgreSQL and Redis.

## Source guide

- frontend/main.jsx contains the React components and reconnect logic.
- app/main.py contains REST routes, WebSocket queues, scoring transactions and leader election.
- app/bus.py connects Redis Pub/Sub and applies the rolling chat limit.
- app/db.py creates the PostgreSQL schema and reads historical deliveries.
- app/cricket.py calculates the score and predictions.
- app/ai.py and app/auth.py handle model guardrails and account security.
- tests/ contains unit and integration tests.
- INTERVIEW_WALKTHROUGH.md covers the demonstration and scaling discussion.

## Git history

The download includes `krikbuzz-history.bundle` with the project's commit history. Optional: from the extracted project folder, run `git clone krikbuzz-history.bundle krikbuzz-repository` to clone the actual commits into a new directory. To submit to your own Git hosting account, set your repository's remote after cloning and push. Never include .env or the database with private data.
