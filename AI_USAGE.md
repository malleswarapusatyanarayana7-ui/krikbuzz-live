# Krikbuzz Live AI usage log

This is a retrospective summary of the development conversation and the application code. The request descriptions are paraphrases. It does not contain private prompts, credentials or user records.

## Development assistance

ChatGPT assisted with design, generated substantial portions of the React and Python implementation, wrote tests, proposed fixes and drafted documentation. The developer selected the stack, requested feature changes, ran the project on Windows, configured external services, pushed the repository and deployed it on Render.

| Task | Request or problem | AI contribution | Evidence or limitation |
| --- | --- | --- | --- |
| Initial build | Create a live cricket centre using React, FastAPI, PostgreSQL, WebSockets and Redis | Generated frontend and backend code, simulator logic, database schema and test scaffolding | The developer installed dependencies, built the frontend and started Uvicorn locally. |
| Database setup | Resolve local connection refusals and DNS errors | Suggested checking the effective host and resolving the hostname separately | A local Psycopg2 connection succeeded using a temporary host address. |
| Redis | Diagnose a connection closed by the server | Identified the TLS requirement and suggested a rediss URL | A local Redis PING succeeded. |
| AI integration | Investigate empty provider responses | Suggested isolating the provider call and testing a different model | A direct Groq request returned HTTP 200 and OK. That test alone does not establish model use for every delivery. |
| Fixtures | Separate earlier games and show each innings in delivery order | Generated schedule routes, team rotation, React views and fixture tests | Development checks covered ordered deliveries and filtering. The developer reported the update worked locally. |
| Administration | Add notices, scheduled breaks, resume and match termination | Generated role-protected controls, dashboard components and tests | Browser checks covered a paused score, notices, resumption, team selection and abandoned game history. |
| Testing | Check replay, scoring and multiple clients | Generated and ran unit and integration tests | A development run passed 11 tests. The 50-client test measures arrival spread across local clients. Hosted latency remains a separate check. |
| Deployment | Publish the app from GitHub | Guided Render setup and supplied an optional split-hosting package | The developer chose the single Render service. Public checks observed the match page and a successful health response. |
| Documentation | Explain the design, trade-offs and AI use | Drafted this log and [ARCHITECTURE.md](ARCHITECTURE.md) from the code and conversation | Review against the submitted commit if local files have changed. |

## AI inside the product

The backend uses an OpenAI-compatible chat completions endpoint. The selected deployment configuration used Groq with `openai/gpt-oss-20b`. The provider and model can be changed through `LLM_BASE_URL`, `LLM_MODEL` and the server-only `LLM_API_KEY`. See [app/ai.py](app/ai.py), [app/cricket.py](app/cricket.py) and [app/main.py](app/main.py).

| Feature | Model input and allowed output | Validation and fallback |
| --- | --- | --- |
| Commentary | Selected delivery facts and two verified lines. Return 0 or 1. | Display a factual line immediately. Accept a valid index and update by sequence. Keep the first option on invalid output or provider failure. |
| Ask the match | A question and an allowed list of intents, such as top_scorer or run_rate | Python calculates statistics from stored match data. Unsupported questions receive a refusal. Local recognition can handle supported questions if the model is unavailable. |
| Chat | Message text for contextual classification as ALLOW or BLOCK | A local filter checks first. Abuse returns 422. If a configured provider fails or returns an invalid decision, the endpoint responds with 503. Without a key only the local filter runs. |
| Innings summary | Five factual candidate highlights. Select three distinct indices. | Validate format, bounds and uniqueness. Otherwise return the first three highlights. |

## How to verify the behavior

1. Inspect recent deliveries from `GET /api/matches/demo/balls?since=<seq>`. Look for `commentaryStatus` values of `pending`, `ai` or `fallback`. A visible line alone cannot establish successful model selection.
2. Ask “Who is the top scorer?” and compare the answer with the relevant scorecards. Ask “Who will win tomorrow?” and check for a refusal.
3. In a test environment, submit a normal message and a moderation test message. Check response codes. A local block alone does not verify the remote moderation call.
4. Simulate a provider outage in an isolated test environment. Confirm that score updates continue and the configured moderation failure path returns 503.

## Limitations and privacy

The model can misclassify a question or message. Restricting output limits invented statistics but cannot guarantee the chosen intent matches the user's meaning. Commentary variety is limited to the verified choices. Questions and chat text may be sent to the AI provider. Avoid submitting sensitive details. Never commit API keys, database URLs with credentials, tokens or real administrator passwords.
