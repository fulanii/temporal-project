# Durable Payments Pipeline
 
Payment webhooks processed as durable [Temporal](https://temporal.io) workflows in Python. Each event runs as a workflow that survives worker crashes, retries failed steps safely, rolls back on failure, and never processes the same payment twice.
 
<!-- Add the crash-recovery GIF here once recorded -->
<!-- ![Worker crash and recovery demo](docs/crash-recovery.gif) -->
 
## Why this exists
 
Payment webhooks are where a lot of production bugs live: the same event arrives twice, a downstream call times out halfway through, a worker restarts mid-charge. The usual fixes (retry loops, status columns, cron jobs that "clean up") get messy fast.
 
Temporal handles this with **durable execution**: workflow state is persisted as an event history, so if a worker dies, another one replays the history and continues exactly where the last one stopped. This project is a small, end-to-end example of that applied to payments.
 
## How it works
 
```
Payment provider ──► FastAPI webhook ──► Temporal workflow (one per event)
                     │                     │
                     │ verify signature    ├─ charge_payment     (activity, retries + timeout)
                     │ dedupe event ID     ├─ update_order       (activity, retries + timeout)
                     │                     ├─ send_receipt       (activity, retries + timeout)
                     │                     ├─ wait for approval  (signal, large amounts only)
                     │                     └─ compensate on failure (saga: undo earlier steps)
                     ▼
                  PostgreSQL (orders, processed events)
```
 
1. **Webhook endpoint** (`FastAPI`) verifies the HMAC signature and starts a workflow using the event ID as the workflow ID. Temporal rejects duplicate workflow IDs, so a replayed or duplicate event is only processed once.
2. **Activities** do the side effects (charge, update order, send receipt). Each has a retry policy and timeouts.
3. **Saga compensation:** if a later step fails after retries, the workflow runs compensating activities in reverse order (for example, refund the charge if the order update fails).
4. **Human approval:** payments above a threshold pause and wait for an `approve` or `reject` signal before charging.
 
## Determinism
 
Temporal replays workflow code to rebuild state, so workflow code must be deterministic: the same history must always produce the same commands. Things that break this, and how this project avoids them:
 
| Source of non-determinism | Why it breaks replay | What this project does instead |
| --- | --- | --- |
| `datetime.now()` / `time.time()` | Different value on replay | `workflow.now()` |
| `random` / `uuid4()` | Different value on replay | `workflow.random()` / `workflow.uuid4()` |
| Network calls, DB queries, file I/O | Results can change between runs | Only inside activities |
| Iterating unordered collections | Order can differ between runs | Sorted or ordered structures only |
| Threads, `asyncio.sleep` | Not recorded in history | `workflow.sleep()` and Temporal timers |
| Changing workflow code with runs in flight | Old histories no longer match | `workflow.patched()` for versioned changes |
 
The Python SDK's workflow sandbox catches many of these automatically. The test suite also includes **replay tests** that run saved workflow histories through Temporal's `Replayer`, so a change that breaks determinism fails CI before it reaches production.
 
## Stack
 
- Python 3.14, [Temporal Python SDK](https://github.com/temporalio/sdk-python)
- FastAPI (webhook endpoint)
- PostgreSQL (orders, processed events)
- Docker Compose (Temporal dev server, Postgres)
- pytest (unit, workflow and replay tests), GitHub Actions (CI)
 
## Project structure
 
```
.
├── app/
│   ├── api.py            # FastAPI webhook endpoint
│   ├── workflows.py      # PaymentWorkflow (deterministic orchestration)
│   ├── activities.py     # charge, update order, send receipt, compensations
│   ├── signatures.py     # webhook HMAC verification
│   └── worker.py         # Temporal worker
├── tests/
│   ├── test_workflow.py  # happy path, retries, saga, approval signal
│   ├── test_idempotency.py
│   ├── test_replay.py    # determinism checks against saved histories
│   └── histories/        # saved workflow histories for replay tests
├── scripts/
│   └── send_event.py     # sends signed test webhooks (including duplicates)
├── docker-compose.yml
└── README.md
```
 
## Run it locally
 
```bash
# 1. Start Temporal and Postgres
docker compose up -d
 
# 2. Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
 
# 3. Start the worker and the API (separate terminals)
python -m app.worker
uvicorn app.api:app --reload
 
# 4. Send a test payment webhook
python scripts/send_event.py --amount 4999
 
# 5. Watch workflows in the Temporal UI
open http://localhost:8233
```
 
## Try the failure cases
 
```bash
# Duplicate delivery: same event sent 3 times, processed once
python scripts/send_event.py --amount 4999 --repeat 3
 
# Large payment: waits for approval
python scripts/send_event.py --amount 250000
temporal workflow signal --workflow-id <event-id> --name approve
 
# Saga rollback: force the order update to fail
python scripts/send_event.py --amount 4999 --fail-step update_order
```
 
**Crash recovery:** send a payment, kill the worker (`Ctrl+C`) while it's mid-workflow, then start it again. The workflow resumes from the last completed step without repeating the charge.
 
## Tests
 
```bash
pytest
```
 
- Workflow tests use Temporal's time-skipping test environment, so retries and timers run instantly.
- Replay tests load histories from `tests/histories/` and fail if current workflow code would produce different commands.
 
## What I learned
 
<!-- Fill in after building: surprises, gotchas, things the docs didn't make obvious -->
 
## Possible next steps
 
- Activity worker in Go (cross-language workers on the same task queue)
- Load test with hundreds of concurrent workflows and tuned worker concurrency
- Real Stripe test-mode integration instead of the simulated provider
 
## License
 
MIT