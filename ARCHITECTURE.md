# Krikbuzz Live architecture

Krikbuzz Live runs one simulated six-over game at a time. The public match ID stays `demo`. A **cycle** identifies an individual game, **innings** identifies the batting side's turn, and **seq** orders deliveries across all games. This lets a fan reconnect across an innings or game change without resetting their position.

## Components

```mermaid
flowchart TD
    Fan["React in the browser"]
    subgraph Render["Render web service"]
        API["FastAPI routes and static assets"]
        Sim["Simulator and cricket rules"]
        Hub["WebSocket hub"]
        Worker["Commentary workers"]
    end
    PG[("Neon PostgreSQL")]
    Bus["Upstash Redis"]
    AI["Groq API"]
    Fan -->|"HTTPS requests"| API
    API -->|"Reads and writes"| PG
    Sim -->|"Commit delivery and score"| PG
    Sim -->|"Publish after commit"| Bus
    API -->|"Chat and controls"| Bus
    Bus -->|"Subscribed events"| Hub
    PG -->|"Replay by sequence"| Hub
    Hub -->|"WSS updates"| Fan
    Sim -->|"Queue delivery"| Worker
    Worker -->|"Choose commentary and highlights"| AI
    Worker -->|"Save commentary"| PG
    Worker -->|"Publish updates"| Bus
    API -->|"Question intent and moderation"| AI
```

[run.py](run.py) starts one Uvicorn worker. [FastAPI](app/main.py) serves the compiled React app and API on the same origin. [The React client](frontend/main.jsx) fetches a snapshot, opens the socket and keeps recent deliveries in local storage. [The service worker](static/sw.js) caches the app shell. A cached score can be stale when offline.

## From a delivery to the screen

1. A PostgreSQL session advisory lock elects one automatic simulator across instances. Use a direct database connection to keep the lock on the same session. During active play the configured sleep interval is 2.5 seconds, plus processing time.
2. The simulator locks the state row inside a transaction. [Match controls](app/controls.py) check scheduled starts and breaks. [Cricket rules](app/cricket.py) apply the weighted random delivery, rotate strike and compute the next score. Wides and no-balls add runs without consuming a legal ball. Run rate is runs × 6 divided by legal balls, or zero before the first legal delivery.
3. The transaction inserts the ball, saves the new state and settles eligible predictions. After commit the service publishes the ball with a factual commentary line. Four background workers can later update commentary by sequence number. AI latency stays outside the score transaction.
4. [The Redis bus](app/bus.py) distributes events to each subscribed process. Each process fans out to its own WebSocket clients. The bus also checks PostgreSQL for missing deliveries every half-second.

## Reconnection and ordering

For a phone that last processed delivery 100, the client opens `/ws?matchId=demo&since=100`. The equivalent HTTP history request is `GET /api/matches/demo/balls?since=100`.

```mermaid
sequenceDiagram
    participant Fan as React
    participant Hub as WebSocket hub
    participant DB as PostgreSQL
    Fan->>Hub: Reconnect with since=100
    Hub->>DB: Fetch seq greater than 100 in ascending order
    DB-->>Hub: 101, 102, 103
    Hub->>Hub: Register client queue before yielding
    Hub-->>Fan: Replay 101, 102, 103
    Note over Hub: New live events wait in the queue
    Hub-->>Fan: Send live delivery 104
```

The writer skips duplicate sequences. React reconnects on gaps. A client whose queue fills (1,024 events) is disconnected so it can replay from storage. Replay guarantees apply to persisted balls. Redis Pub/Sub does not retain a complete history of chat, notices or leaderboard events. The client refreshes current data separately.

## Data model

[Database initialization](app/db.py) creates five tables. Startup in [app/main.py](app/main.py) adds the chat cycle column and a deliveries index on `(cycle, seq)`.

| Table | Key | Stored information and constraints |
| --- | --- | --- |
| users | id | Unique email, name, salted password hash and fan or admin role |
| balls | seq | Cycle, innings, over number, JSON delivery and score snapshot in payload, commentary and AI status |
| predictions | id | User reference, cycle, innings, over number, chosen bucket, actual result and points |
| chat | id | User reference, text, creation time and game cycle |
| settings | key | Text values for current state, archived control records and an authentication secret if no environment secret is provided |

```mermaid
erDiagram
    USERS ||--o{ PREDICTIONS : submits
    USERS ||--o{ CHAT : posts
    USERS {
        bigint id PK
        text email UK
        text role
    }
    PREDICTIONS {
        bigint id PK
        bigint user_id FK
        int cycle
        int innings
        int over_no
        text bucket
        int points
    }
    CHAT {
        bigint id PK
        bigint user_id FK
        int cycle
        text created_at
    }
```

Cycle is a logical grouping key. Fixtures are derived from stored deliveries, the team rotation and admin plans. There is no separate matches table.

## Rules and access

- **Authentication.** [Authentication code](app/auth.py) uses salted PBKDF2-SHA256 hashes and signed 24-hour bearer tokens. Signup creates a fan. The server reloads the user role for protected actions. Missing credentials produce 401 and insufficient privileges produce 403.
- **Predictions.** The prediction endpoint locks the same state row as the simulator. The first delivery attempt closes the over's window, including a wide. A unique constraint on `(user_id, cycle, innings, over_no)` prevents duplicate entries. Matching the actual bucket earns 10 points, an adjacent bucket earns 3, and the remaining choice earns 0. Rankings aggregate across games.
- **Chat.** Redis applies a five-submission sliding limit per user over ten seconds before moderation. Rejected attempts also consume capacity. Approved messages are stored and broadcast. See [AI usage](AI_USAGE.md) for failure behavior.
- **Administration.** Only admins can use `POST /api/matches/demo/control` and `POST /api/matches/demo/simulate`. Breaks can take effect immediately or after an over. Ending a game preserves deliveries and voids pending predictions. Scheduled waiting periods and breaks interrupt the demo. Clear them before continuous-feed testing.

## Trade-offs and operating limits

| Decision | Benefit | Limitation and next improvement |
| --- | --- | --- |
| PostgreSQL snapshots with each ball | Straightforward ordered recovery | Storage grows over time. Page long replays and cache recent snapshots. |
| Redis Pub/Sub with database recovery | Multiple instances can share a feed | Non-ball events can be lost. Add a durable event log where full replay is needed. |
| Synchronous Psycopg2 in an async server | Simple state transactions | Slow queries can block the event loop. Move to an async pool with a dedicated lock session. |
| One service for UI, API and simulator | Simple deployment | Free hosting can sleep. Continuous play requires always-on compute and monitoring. |
| Browser token storage | Session survives refresh | JavaScript can access tokens. Harden against XSS and consider HttpOnly cookies with CSRF protection. |

At 100,000 clients, measure socket memory, network bandwidth, event-loop delay and reconnect load first. A hypothetical 2 KB delivery every 2.5 seconds would require about 80 MB/s of outbound payload before overhead. Partition connections across gateway instances, separate the simulator and AI workers, and stagger reconnects.

## Verification

Use isolated test services and run `python -m unittest discover -s tests -v`. The [contract test](tests/test_contract.py) starts two local processes, connects 50 clients and compares arrival times across clients for three deliveries. This measures arrival spread. Measuring the hosted one-second requirement also needs end-to-end timing from generation to receipt. The health endpoint checks HTTP responsiveness only.
