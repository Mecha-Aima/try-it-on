## Current State of the Pipeline

The `try-it-on` backend is a FastAPI service (`backend/app/main.py`, `routes/`) that orchestrates four AI service calls through Python `Protocol` interfaces defined in `app/ai/interfaces.py`: `segment_and_embed`, `select_outfit`, `enhance_prompt`, and `generate_tryon`. All external AI calls (hosted on Hugging Face — SegFormer, Marqo-FashionSigLIP, Qwen2-VL, and the upcoming CatVTON endpoint) are wrapped in a synchronous retry-with-backoff helper, `call_with_retry` in `app/ai/resilience.py`, which retries transient failures like HTTP 429 up to 3 times with exponential backoff before re-raising. This is the single resilience mechanism in the codebase today — there is no queue, no background worker, and no persisted job state beyond what a result file on disk implies.

The most exposed part of the pipeline is `routes/visualize.py`. The current `POST /visualize` handler is explicitly documented as a Phase 0 stub that "runs the stub TryOnService synchronously and returns immediately," with a comment that "Phase 3 replaces this with an async job + CatVTON API call". It validates the avatar and outfit items, then calls `tryon_service.generate_tryon(...)` **inline within the request-response cycle**, writes the resulting PNG to `uploads/results/{user_id}/{job_id}.png`, and returns a `VisualizeResponse`. The companion `GET /visualize/{job_id}` endpoint just checks whether that file exists on disk — there is no real job table, no status enum backed by persistent state beyond a boolean "file present". This is precisely the gap the user's question targets: if CatVTON (Phase 3) takes 10+ seconds per generation on hosted, rate-limited, ZeroGPU infrastructure — the dev spec pins CatVTON's average generation time at roughly 11 seconds on an A100, likely slower on a shared free-tier Space — a page reload during that window currently loses all context, because nothing survives except a file that may or may not exist yet.

The chat pipeline (`routes/chat.py`) has similar exposure: it chains VLM prompt enhancement, text embedding, ChromaDB vector search, and outfit selection synchronously inside one request, each external call wrapped in `call_with_retry`. The CHANGELOG confirms Phase 2 shipped this way, with retries as the only resilience layer, and flags CatVTON integration and the async job model as explicit Phase 3 next steps. The `requirements.txt` currently has no task-queue dependency (no Celery, no `redis`, no `pika`/`amqp`) — this is genuinely a from-scratch integration.

## Why FastAPI's Built-in BackgroundTasks Isn't Enough Here

FastAPI ships a native `BackgroundTasks` primitive that runs a function after the response is sent, in the same process. It is the simplest possible option, but it is unsuitable for the try-on generation and chat-recommendation paths in this project for three concrete reasons grounded in current guidance: it does not persist state across process restarts, it runs in the same worker process (so a long-running CatVTON call still blocks that worker's concurrency slot), and it provides no built-in status/result tracking mechanism. Community consensus for 2026-era FastAPI apps is explicit — use `BackgroundTasks` for lightweight, non-critical, fire-and-forget actions like sending a notification email, and move to a dedicated task queue (Celery, ARQ, or similar) the moment a task is long enough to risk a timeout, needs retries, or needs status polling that survives a browser reload. Try-on generation and outfit-recommendation chat calls fail all three of those tests: they call rate-limited hosted inference, take multiple seconds, and are exactly the flows the user wants to survive a page reload. This directly rules out patching `BackgroundTasks` onto `visualize.py` as a durable fix and confirms Celery + a broker is the right-sized tool, matching what the dev spec already anticipated ("Phase 3 replaces this with an async job").[^1][^2][^3][^4]

## RabbitMQ vs Redis as the Broker

Celery is broker-agnostic, and the two realistic options are RabbitMQ (as the user specified) and Redis. Official Celery documentation states RabbitMQ handles larger messages and delivery guarantees better, while Redis is faster for small, frequent messages but risks congestion under bursty large payloads and needs careful persistence tuning if used as a broker. Since this pipeline's task payloads should be lightweight (job IDs and paths, not raw image bytes — see design below), either broker technically works, but current community guidance is consistent: RabbitMQ gives stronger delivery guarantees, native dead-letter and retry semantics via AMQP, and easier operational monitoring out of the box, which matters more here than raw throughput since traffic volume is low. Given the user explicitly asked for RabbitMQ and it is the more delivery-guaranteed option for jobs that must not be silently dropped (a lost try-on job is a bad UX), RabbitMQ is confirmed as the broker of choice. For the **result backend** — the store Celery uses to hold task state and return values, which is separate from the broker — the officially recommended pairing is RabbitMQ as broker + Redis as backend, since RabbitMQ's own `rpc://` backend creates ephemeral per-client queues that don't survive well for polling from a web client. If avoiding a second infra dependency is a priority, Celery also supports database-backed result backends (e.g., via SQLAlchemy against the existing NeonDB Postgres instance), which is arguably the simplest addition here since NeonDB is already provisioned and no new persistence layer needs to be stood up.[^5][^6][^7][^8][^9][^1]

| Component | Recommended choice | Why | Alternative |
|---|---|---|---|
| Broker | RabbitMQ | Strong delivery guarantees, AMQP retry/DLX semantics, matches user's ask[^6][^8] | Redis (simpler ops, weaker guarantees) |
| Result backend | Postgres (existing NeonDB) via SQLAlchemy, or Redis | Reuses existing DB, no new service to run; Redis is faster if added anyway | RabbitMQ `rpc://` backend (not ideal for polling)[^5] |
| Worker concurrency | `prefork` pool, small `--concurrency` (2–4) | Matches CPU-bound + I/O-bound mix of local embedding calls and hosted-API waits | `gevent`/`eventlet` pool if I/O-bound calls dominate |

## Where Celery Workers Fit in the Existing Pipeline

Two flows in the dev spec's architecture diagram are natural candidates for conversion to Celery tasks, and both map to code that already exists as stubs or synchronous calls: the **visualize flow** (`outfit_images + avatar → [CatVTON Service] → generated_image`) and, secondarily, the **chat flow** (`prompt → [VLM Service] → enhanced_query → [Vector Search] → candidates → [FashionCLIP Selector] → outfit`). Given the user's stated priority — "avoid losing all progress if the user reloads the page mid-generation" — and the instruction to keep changes quick and non-tedious, the visualize flow should be tackled first since it is both the most time-consuming call and the one the dev spec has already flagged for async conversion.

### Step 1 — Add Celery app and a `tasks.py` module (new file, ~30 min)

A new `backend/app/tasks.py` module should instantiate a `Celery` app pointed at RabbitMQ (`amqp://` URL, added to `config.py`'s `Settings` alongside the existing `database_url` pattern) and define one task, `generate_tryon_task(job_id, avatar_path, outfit_paths)`, that reads the images from disk, calls the existing `tryon_service.generate_tryon(...)` (the same call already made inline in `visualize.py`), writes the result PNG, and updates a job status row. Passing file paths rather than raw image bytes into the task keeps messages small — this avoids the RabbitMQ large-message caveat and lets the task read from the same `uploads/` directory the FastAPI process already uses. Retry logic already exists in `app/ai/resilience.py` and can be reused inside the task body, or replaced with Celery's native `autoretry_for` / `retry_backoff` task decorators, which are the currently recommended idiom for retryable tasks and reduce boilerplate versus a manual loop.[^7][^10]

### Step 2 — Add a `visualize_jobs` table (new migration, ~20 min)

A small Postgres table — `visualize_jobs(id, user_id, status, result_image_path, error_message, created_at, updated_at)` — replaces the current "check if a file exists on disk" logic in `GET /visualize/{job_id}`. This is a minimal addition consistent with the existing migration pattern already used for the `002_wardrobe_overrides.sql` change referenced in the backend gaps backlog. Because it's just one more Postgres table on infrastructure that already exists, this is the lowest-friction way to make job status **durable and reload-safe**: a page reload just re-fetches `GET /visualize/{job_id}`, which now reads from Postgres instead of guessing from file presence.

### Step 3 — Rewire `POST /visualize` to enqueue instead of executing inline

The handler in `visualize.py` currently does all its validation (avatar ownership, outfit item ownership) synchronously — that part should stay as-is, since it's fast and needs to fail immediately with a 404 if invalid. Only the final `tryon_service.generate_tryon(...)` call and file write need to move into the Celery task. The endpoint becomes: validate → insert a `visualize_jobs` row with status `queued` → call `generate_tryon_task.delay(job_id, ...)` → return `202 Accepted` with the job ID immediately, matching the FastAPI-Celery pattern used in nearly every current reference implementation of this exact stack. `GET /visualize/{job_id}` then reads the Postgres row and, optionally, cross-checks the Celery `AsyncResult` state for extra granularity (`PENDING`, `STARTED`, `SUCCESS`, `FAILURE`) — though since the Postgres row already tracks status, this cross-check is optional and only useful for surfacing "in-progress" vs. "queued" distinctions to the UI.[^11][^12][^13][^14][^15]

### Step 4 — Frontend: replace the fake `generated` state with real polling

`Visualize.tsx` currently sets `generated=true` synchronously on button click and swaps in static Unsplash placeholder images — it has no real polling loop because there's no real job to poll. Once the backend returns a `job_id` from `POST /visualize`, the frontend should start a `setInterval`/polling loop against `GET /visualize/{job_id}` every 1–2 seconds until `status` is `complete` or `failed`, which is the standard, currently-recommended client pattern for Celery-backed async endpoints. Critically, because `job_id` and status now live in Postgres rather than transient React state, a page reload can re-fetch the same `job_id` (stored in `localStorage` or the URL) and resume polling exactly where it left off — this is what actually solves the "lose progress on reload" problem, not the Celery worker itself. Long-polling or Server-Sent Events (SSE) are viable low-effort upgrades over plain interval polling if snappier UX is wanted later, and FastAPI has first-class SSE support via `EventSourceResponse`, but plain polling is the faster initial implementation and should be shipped first given the "quick to implement" constraint.[^16][^17][^18][^19][^20][^21]

## Handling Rate Limiting and Parallel Requests

The hosted HF inference endpoints (SegFormer, Qwen2-VL, and CatVTON's ZeroGPU Space) are the actual rate-limit bottleneck, as the dev spec's risk section explicitly notes under "Free-tier rate limits (Weakness)". Moving `generate_tryon` calls into a Celery worker gives two rate-limiting benefits essentially for free, beyond just not blocking the FastAPI event loop: first, worker `--concurrency` can be capped low (e.g., 2) specifically for the queue that talks to CatVTON, which throttles how many hosted calls fire simultaneously regardless of how many users click "Generate" at once — this is the textbook use of Celery's queue routing feature to isolate a rate-limited external dependency from other traffic. Second, because failed hosted calls due to 429s now retry inside a background worker rather than a live HTTP request, users are not stuck holding an open connection during backoff — the existing `call_with_retry` exponential-backoff logic can run for longer, more forgiving windows inside a task without any user-facing timeout risk, which is a direct capability upgrade over the current synchronous implementation.[^10]

For "parallel requests" in the sense of multiple users hitting `/visualize` or `/chat/message` simultaneously, the FastAPI process itself is already async-capable (routes use `async def` and `aiofiles` for non-blocking file I/O), so the API layer isn't the bottleneck — the shared hosted-inference endpoints are. Celery workers act as a shared throttle point: even with 50 concurrent `POST /visualize` calls, only as many CatVTON calls as `--concurrency` allows will run at once, and the rest queue safely in RabbitMQ rather than each spawning its own retry storm against an already-rate-limited endpoint. This is a meaningfully better outcome than the current per-request retry approach, where every concurrent request independently retries and can compound 429 pressure on the hosted Space.

## Recommended Scope for a "Quick" First Pass

Given the explicit constraint that suggestions must be quick to implement, the highest-leverage, lowest-effort slice is: (1) add Celery + RabbitMQ as dependencies and a `tasks.py` with one task wrapping the existing `generate_tryon` call, (2) add one small `visualize_jobs` table, (3) change `POST /visualize` to enqueue and `GET /visualize/{job_id}` to read from that table, and (4) add a polling loop in `Visualize.tsx` keyed off a `job_id` persisted in the URL or `localStorage`. This directly targets the Phase 3 CatVTON integration the CHANGELOG already flags as the next step, requires no changes to the segmentation, embedding, or selector code paths, and does not touch the chat pipeline at all — chat's VLM/vector-search/selector chain is comparatively fast (no diffusion model) and is lower priority for this pattern unless profiling later shows otherwise. Applying the same job-table-plus-polling pattern to chat later, if needed, is a mechanical repeat of the same four steps rather than new architecture.

## Suggested Compose/Ops Addition

Since RabbitMQ and a Celery worker are new runtime processes, a `docker-compose.yml` addition (RabbitMQ container + one worker service running `celery -A app.tasks worker --concurrency=2 -Q visualize`) is the standard, minimal way to stand this up locally and in deployment, matching the pattern used across current FastAPI+Celery+RabbitMQ reference projects. Optionally, Flower (`celery -A app.tasks flower`) can be added for a zero-code monitoring dashboard of queue depth and task status during development, which is useful for verifying the rate-limit throttling behavior described above without writing custom instrumentation.[^12][^22][^10]

---

## References

1. [When to use background tasks considering their non-persistence?](https://www.reddit.com/r/FastAPI/comments/1rabwtb/when_to_use_background_tasks_considering_their/) - For tasks that require dependability, I recommend steering clear of the built-in BackgroundTasks.
In...

2. [How are you actually managing background/async tasks in FastAPI in ...](https://www.reddit.com/r/FastAPI/comments/1sbnurr/how_are_you_actually_managing_backgroundasync/) - I employ BackgroundTasks in a production environment.
For applications with significant traffic or p...

3. [What's the difference between FastAPI background tasks ...](https://stackoverflow.com/questions/74508774/whats-the-difference-between-fastapi-background-tasks-and-celery-tasks) - Recently I read something about this and the point was that celery is more productive. Now, I can't ...

4. [Celery Deep Dive: When and Why You Need It Beyond ...](https://www.linkedin.com/pulse/celery-deep-dive-when-why-you-need-beyond-fastapi-tasks-farhan-i-omi-nkgnf) - Use FastAPI BackgroundTasks for simple, non-critical tasks tied to request lifecycle. Use Celery whe...

5. [Understanding tasks, brokers, workers, and backends in ...](https://dev.to/tylerlwsmith/defining-tasks-brokers-workers-and-backends-in-celery-1982) - The backend stores the outcome and returned result. The backend does not store the status of yet-to-...

6. [Do you recommend using RabbitMQ or Redis as a ...](https://www.reddit.com/r/django/comments/loqmad/do_you_recommend_using_rabbitmq_or_redis_as_a/) - Do you recommend using RabbitMQ or Redis as a Message Broker for Celery?

I'm using Django and Docke...

7. [Backends and Brokers — Celery 5.6.3 documentation](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/index.html) - RabbitMQ handles larger messages better than Redis, however if many messages are coming in very quic...

8. [Redis vs RabbitMQ for Job Queues](https://oneuptime.com/blog/post/2026-03-31-redis-vs-rabbitmq-for-job-queues/view) - Redis and RabbitMQ are the two most common choices, Redis with BullMQ is the pragmatic choice for mo...

9. [Celery + Redis at Scale: Designing a Reliable and Efficient ...](https://dev.to/artemooon/celery-redis-at-scale-designing-a-reliable-and-efficient-task-queue-in-production-27nh) - RabbitMQ provides stronger delivery guarantees out of the box — durable queues, acknowledgments, and...

10. [Celery tasks checklist - DevChecklists](https://devchecklists.com/en/checklist/celery-tasks-checklist) - 1. Best Practices · Prefer RabbitMQ or Redis as broker (never use a relational database as productio...

11. [Using Celery + RabbitMQ With FastAPI](https://blog.stackademic.com/using-celery-rabbitmq-with-fastapi-2e6f0236841e) - Using Celery + RabbitMQ With FastAPI Hello universe, today I am going to share my recent experience ...

12. [Building a FastAPI Application with Celery, RabbitMQ, and ...](https://blog.devgenius.io/building-a-fastapi-application-with-celery-rabbitmq-and-postgresql-dockerized-a-step-by-step-e4583bde4d6b) - In this tutorial, we will walk you through setting up a FastAPI application with asynchronous task h...

13. [FastAPI, RabbitMQ, Celery: what's wrong with the code?](https://stackoverflow.com/questions/75352305/fastapi-rabbitmq-celery-whats-wrong-with-the-code) - FastAPI app: Copyimport fastapi as _fastapi from celery import Celery from celery.result import Asyn...

14. [How to check task status in Celery? - python](https://stackoverflow.com/questions/9034091/how-to-check-task-status-in-celery) - How does one check whether a task is running in celery (specifically, I'm using celery-django)? I've...

15. [Custom Celery Task States](https://celery.school/custom-celery-task-states) - Celery knows six built-in states: STARTED (task has been started) setting task_track_started = True ...

16. [Polling a Celery Task with Ajax](https://stackoverflow.com/questions/78013425/polling-a-celery-task-with-ajax) - I have a view that calls the Celery task and gets the result of the task. It then renders the templa...

17. [How do I return the result of a celery task to the client?](https://www.reddit.com/r/django/comments/1wx587/how_do_i_return_the_result_of_a_celery_task_to/) - Each of celery's delayed tasks returns what is effectively a taskid - an id that you can use to retr...

18. [Background Tasks with Celery](https://flask.palletsprojects.com/en/stable/patterns/celery/) - We enable a result backend, but ignore results by default. poll for the result using the second rout...

19. [Server-Sent Events (SSE)](https://fastapi.tiangolo.com/tutorial/server-sent-events/) - SSE is a standard for streaming data from the server to the client over HTTP. Each event is a small ...

20. [How to send server-side events from python (fastapi) upon ...](https://stackoverflow.com/questions/58895486/how-to-send-server-side-events-from-python-fastapi-upon-calls-to-a-function-th) - I have the following problem: given a backend running fastapi, that has a streaming endpoint, which ...

21. [fastapi-sse](https://pypi.org/project/fastapi-sse/) - Server-Sent Events (SSE) provide a way to stream real-time updates from the server to the client ove...

22. [sumanentc/fastapi-celery-rabbitmq-application: Sample ...](https://github.com/sumanentc/fastapi-celery-rabbitmq-application) - Sample application utilizing FastAPI, Celery with RabbitMQ for task queue. RabbitMQ is also used as ...

