# Round 2 walkthrough: Krikbuzz Live

## 90-second introduction

"I built Krikbuzz Live around the requirement that the score arrives immediately and that reconnecting fans never miss a delivery. FastAPI runs a deterministic score state machine and a simulator. Each delivery is assigned a globally increasing sequence number and persisted in PostgreSQL before being broadcast to independent WebSocket clients. The mobile-first dashboard includes scoring, prediction buckets, a leaderboard, moderated chat, and a grounded question-answering assistant.

The LLM is deliberately not the source of match statistics. It selects from verified commentary choices and classifies questions to fixed data queries. The database calculates the actual values. This keeps AI latency away from live score delivery and prevents invented numbers."

## Demo sequence

1. Open the home page and show the scoreboard changing every ~2.5 seconds.
2. Open a second browser/incognito window and show both receiving the same sequences.
3. Create a fan account. Sign in and predict the next over. Try a second prediction for the same over: server rejects with 409. Watch points appear after the over.
4. Disconnect one browser or use DevTools Network > Offline. Wait 10 seconds and reconnect. Show missed deliveries appear in order.
5. Send a normal chat message and show it in both browsers. Send a harmless moderation-test insult such as "You are an idiot" to show HTTP 422. Send six rapid messages to demonstrate 429.
6. Ask "Who is the top scorer?", "What's the run rate?", and "What happened on the last ball?". Ask an unrelated/future question; it refuses. Show LLM configuration if a key is set (never reveal the key).
7. Sign in as admin and simulate a ball. Explain why a fan receives 403. Show Swagger docs.
8. Run tests and explain the 50-client fanout measurements. Do not claim a hosted benchmark from a local test.

## Q: How does a reconnecting fan catch up?

- A delivery has an increasing integer seq across the entire demo lifetime, persisted with score and commentary.
- The client stores the last received seq locally and reconnects with /ws?matchId=demo&since=lastSeq.
- Inside the single event-loop turn the server snapshots all persisted later balls and registers the client's private bounded queue. No publish can interleave between these synchronous operations.
- The writer sends the snapshot ordered ascending, then drains the queue (which includes any new balls generated while replaying).
- The client ignores duplicates and checks for a gap. On a gap or disconnection, reconnect again with the last successfully processed seq.
- If a client is too slow, the hub closes it instead of dropping deliveries silently. The persistent log is the recovery source.

## Q: How do you stop the AI from inventing statistics?

- Score calculations are pure functions. All numerical facts come from saved ball data and match state.
- The LLM receives only the ball and two factually grounded commentary options, and returns an index (0 or 1). Any malformed answer falls back to a verified line.
- Questions are mapped to an allowlisted intent (score, top scorer, current run rate, wickets, extras, batting, boundaries, target, balls remaining, last ball, etc.). Query results are formatted by the application; the LLM never returns a numerical answer directly.
- Unsupported questions return a refusal. The key is optional for local operation but real LLM mode requires a provider account and should be verified before the interview.
- AI calls use timeouts; one worker per socket is not needed. Four background workers handle commentary enrichment. Live score is broadcast first.

## Q: What breaks first at 100,000 fans?

Each instance’s socket hub and network egress are likely the first bottlenecks. Each ball currently loops over all connected per-client queues, which is O(number of connected fans). The server also keeps socket state and queue memory, and serializes payloads per peer. Large reconnect bursts would stress PostgreSQL queries and disk/network output. Synchronous database calls can also stall an instance during large replays.

Further production work would extend the current two-instance setup.

- One elected simulator/ingest service per match, using a distributed lock or partitioned durable stream. PostgreSQL authoritative sequence and ball journal with unique (match_id, seq) constraint; write score and prediction settlement atomically.
- A transactional outbox or durable stream for committed ball events. Redis Streams / Kafka for durable transport and Redis pub/sub for efficient per-match live notifications. Do not rely on transient pub/sub alone to recover missed deliveries.
- Multiple stateless API and WS gateway instances behind a TLS load balancer. Match rooms partitioned across gateways; each gateway receives a ball once and broadcasts locally. Shared Redis-based rate limiting, session handling and cached leaderboard.
- Reconnect protocol: gateway subscribes and buffers live notifications, snapshots committed high-water mark, fetches history through that mark, deduplicates buffered messages by seq and then switches to live mode. If a gap is detected, fetch durable history.
- Compact ball event JSON, bounded queues, shared serialization, batching of noncritical leaderboard events, heartbeat, and slow-client backpressure. Cache popular read-only scores; use indexed replay queries and snapshot checkpoints for new clients.
- Async AI queue with retry/backoff, provider quota management, and no blocking of the live pipeline. Rate-limit chat and ask requests.
- Load-test connection memory, events/second, p95/p99 latency, error rates and network bandwidth. 100k concurrent users has not been tested.

## Common follow-up questions

**Why FastAPI and PostgreSQL?** FastAPI supports native async WebSocket endpoints and automatic request validation. PostgreSQL provides durable replay, row locking for predictions and an advisory lock for simulator election. Redis distributes live events to both FastAPI instances and shares the chat rate limit. React maintains a local sequence cursor and renders native WebSocket updates.

**Why sequence rather than timestamps?** Timestamps can collide and clocks differ. A sequence gives one unambiguous ordered history and exact replay cursor.

**How are predictions atomic?** The server validates the window using current state and inserts under a unique constraint; neither client timing nor a disabled button is trusted. Score state and point settlement commit together at an over or innings end.

**What happens on illegal deliveries?** Wides and no-balls add extras/runs and do not increment legalBall count. They still consume a sequence number and lock the over. Run rate is runs*6/legalBalls.

**Why no public admin password?** Secrets are configured on the server only. Signup always sets role fan; token verification reads the persisted user's role on each restricted endpoint.

**What happens on restart?** PostgreSQL retains the match state, last seq, predictions, users and chats. The simulator resumes with the next sequence. AI pending jobs are resumed; old incomplete commentary retains its factual fallback.

**What is still unfinished?** A public hosted deployment, background push subscriptions, Docker verification, and real LLM provider verification. Do not claim these as tested. The code includes local grounded and offline-capable fallbacks plus the Docker setup.
