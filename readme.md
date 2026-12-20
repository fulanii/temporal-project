# Durable Payments Pipeline

> **Learning / portfolio project.** I built this to learn [Temporal](https://temporal.io) by building something real, step by step. Activities are simulated (no real payments or database); see [Simulated services](#simulated-services).

Payment events processed as durable [Temporal](https://temporal.io) workflows in Python. Each payment runs as a workflow that survives worker crashes, retries failed steps automatically, and refunds the customer if a later step fails.

<!-- Add the crash-recovery GIF here once recorded -->
<!-- ![Worker crash and recovery demo](docs/crash-recovery.gif) -->

## Why this exists

Payment processing is where a lot of production bugs live: the same event arrives twice, a downstream call times out halfway through, a worker restarts mid-charge. The usual fixes (retry loops, status columns, cron jobs that "clean up") get messy fast.

Temporal handles this with **durable execution**: workflow state is persisted as an event history, so if a worker dies, another one replays the history and continues exactly where the last one stopped. This project is a small, end-to-end example of that applied to payments.

## How it works

```
Payment provider ──► FastAPI webhook ──► PaymentWorkflow (one per payment)
                     │                    │
                     │ verify HMAC        ├─ charge_payment   retries until success
                     │ start workflow     ├─ update_order     max 2 attempts
                     │                    │    └─ on failure: refund, then fail the workflow
                     │                    └─ send_receipt     retries until success
```

1. **Webhook:** `POST /webhook/payment` checks the request's HMAC signature, validates the body, and starts a `PaymentWorkflow` with `start_workflow`, so it replies right away instead of waiting for the payment to finish (see [Webhook](#webhook)).
2. **Charge:** `charge_payment` charges the customer and returns a charge ID. It retries until it succeeds. If the charge never goes through, there is nothing to undo.
3. **Update order:** `update_order` marks the order as paid. It gets at most 2 attempts, and `InvalidOrderError` is non-retryable, so it fails right away.
4. **Saga compensation:** if `update_order` fails for good, the workflow runs `refund` (which retries until it succeeds, because a compensation must not give up). It then raises an `ApplicationError`, so the workflow shows as **Failed** in the UI with a clear reason.
5. **Receipt:** `send_receipt` runs only after the order is updated. It is outside the saga on purpose: a failed email should never refund a payment.

## Webhook

`app/api.py` has one endpoint, `POST /webhook/payment`, that acts like a real payment provider's webhook receiver:

1. FastAPI first validates the body against the `PaymentEvent` Pydantic model. Bad data returns **422** before any of the endpoint's code runs.
2. Reads the **raw request body** and computes `HMAC-SHA256(SECRET_KEY, raw_body)`. The raw bytes matter: parsing the JSON and serializing it again can change them and break the signature.
3. Compares it to the `X-Signature` header with `hmac.compare_digest` (constant time, so it doesn't leak timing information). A missing or wrong signature returns **401**.
4. Starts the workflow on `payment-task-queue` and returns `{"status": "started", "workflow_id": ...}`.

`scripts/send_events.py` plays the provider: the `WebhookScripts` class builds a fake event, signs the exact bytes it sends, and POSTs them. It can also send the same event several times (`--repeat`) or a wrong signature (`--bad-signature`).

> **Not done yet:** the endpoint still starts the workflow with placeholder input and a random workflow ID, so a repeated event currently starts a new workflow each time. Next step: pass the event's fields to the workflow and use `event_id` as the workflow ID (see [Possible improvements](#possible-improvements)).

## Simulated services

Every activity is simulated with `asyncio.sleep` (latency) and `random` (failures), so retries and the saga can be seen without real accounts. In production each one would be replaced by a real API or database call:

| Activity | Simulates | Failure rate | Would be replaced by |
| --- | --- | --- | --- |
| `charge_payment` | Charging the customer | 30% | Payment provider API (e.g. Stripe), with an idempotency key |
| `update_order` | Marking the order as paid | ~3% | Database write (e.g. PostgreSQL) |
| `send_receipt` | Sending the confirmation email | 40% | Email API (e.g. Resend, AWS SES) |
| `refund` | Refunding the charge | 10% | Payment provider refund API |

`random` and `asyncio.sleep` are fine inside activities. They are never used inside the workflow, because they would break determinism (see below).

## Determinism

Temporal replays workflow code to rebuild state, so workflow code must be deterministic: the same history must always produce the same commands. The workflow follows these rules:

| Source of non-determinism | Why it breaks replay | Deterministic alternative |
| --- | --- | --- |
| `datetime.now()` / `time.time()` | Different value on replay | `workflow.now()` |
| `random` / `uuid4()` | Different value on replay | `workflow.random()` / `workflow.uuid4()` |
| Network calls, DB queries, file I/O | Results can change between runs | Only inside activities |
| Iterating unordered collections | Order can differ between runs | Sorted or ordered structures only |
| Threads, `asyncio.sleep` | Not recorded in history | `workflow.sleep()` and Temporal timers |
| Changing workflow code with runs in flight | Old histories no longer match | `workflow.patched()` for versioned changes |

The Python SDK's workflow sandbox catches many of these automatically.

## Stack

- Python 3.13, [Temporal Python SDK](https://github.com/temporalio/sdk-python)
- Temporal CLI dev server (local Temporal server + web UI)
- FastAPI + Pydantic (webhook endpoint and request validation)
- httpx (test webhook sender), python-dotenv (loads `SECRET_KEY` from `.env`)

## Project structure

```
.
├── app/
│   ├── workflows.py         # PaymentWorkflow (deterministic orchestration + saga)
│   ├── activities.py        # charge, update order, send receipt, refund (simulated)
│   ├── models.py            # PaymentParams dataclass passed to activities
│   ├── custom_exception.py  # InvalidOrderError (non-retryable)
│   ├── worker.py            # Temporal worker
│   └── api.py               # FastAPI webhook: HMAC check, starts PaymentWorkflow
├── scripts/
│   └── send_events.py       # WebhookScripts: builds, signs and sends test webhooks
├── docs/
│   ├── screenshots/         # images used in this readme
│   ├── explanation.md       # what Temporal is, why and who uses it
│   └── notes.md             # my learning notes
├── .env                     # SECRET_KEY for webhook signatures (not committed)
└── requirements.txt
```

## Run it locally

```bash
# 1. Start the Temporal dev server (UI at http://localhost:8233)
temporal server start-dev

# 2. Install dependencies
python3.13 -m venv venv-temporal && source venv-temporal/bin/activate
pip install -r requirements.txt

# 3. Create .env in the project root with the webhook signing secret
echo "SECRET_KEY=change-me" > .env

# 4. Start the worker (separate terminal)
cd app && python worker.py

# 5. Start the API (separate terminal)
cd app && uvicorn api:app --reload

# 6. Send a signed test webhook (separate terminal, from the project root)
python scripts/send_events.py
```

Then open the workflow in the Temporal UI to see each activity, its attempts and any failures.

## Try the failure cases

**Retries:** run `send_events.py` a few times. With a 30% failure rate on `charge_payment`, some runs show failed attempts in the worker logs and the UI, followed by an automatic retry that succeeds. There is no retry code in the project; Temporal handles it.

**Bad signature:** `python scripts/send_events.py --bad-signature` returns 401, and no workflow is started.

**Saga rollback:** temporarily set the failure rate in `update_order` to `1.0`. The UI shows 2 failed attempts, then `refund` runs, then the workflow is marked Failed with "order update failed, payment refunded".

**Crash recovery:** start a payment, and once `charge_payment` has completed, kill the worker (`Ctrl+C`) during `update_order`. Start the worker again: the workflow resumes from `update_order` without charging again.

## Screenshots

**Sending signed webhooks.** One event, then the same event 10 times with `--repeat 10`:

![Terminal output of send_events.py sending one event, then the same event 10 times](docs/screenshots/webhook-send-events.png)

**The Temporal UI.** Every webhook became a `PaymentWorkflow`. The 10 duplicate deliveries show up as 10 separate workflows, which is why using `event_id` as the workflow ID is the first item in [Possible improvements](#possible-improvements):

![Temporal Web UI listing PaymentWorkflow runs: running, completed and failed](docs/screenshots/temporal-ui-workflows.png)

## Done

- `PaymentWorkflow` with charge, update order and receipt
- Retry policies, non-retryable errors and timeouts
- Saga compensation (refund when the order update fails)
- FastAPI webhook that verifies the HMAC signature and starts the workflow
- `WebhookScripts` test sender (signed events, repeats, bad signatures)

## Possible improvements

- Pass the event's fields to the workflow instead of placeholder input
- Use `event_id` as the workflow ID, with an ID reuse policy that rejects duplicates, so a repeated event is processed once (right now `--repeat 10` starts 10 workflows)
- Create the Temporal client once at startup instead of per request
- Human approval: payments above a threshold wait for an `approve` or `reject` signal
- Idempotency keys on `charge_payment`, so a retried activity can never double-charge
- Tests with Temporal's time-skipping test environment, plus replay tests against saved histories

## What I learned

- **Temporal retries for you.** First run, `charge_payment` failed and Temporal just retried it until it worked. Zero retry code from me.
- **Workflow = the recipe, activities = the steps.** The workflow decides everything: what runs, in what order, what to do on failure. The client only sends the input data.
- **Activities do the I/O, workflows stay deterministic.** `random` and `asyncio.sleep` are fine in activities, never in the workflow, because Temporal replays workflow code after a crash.
- **Not every failure is equal.** Charge fails → stop. Order update fails → refund (saga). Email fails → don't refund someone because an email failed, so `send_receipt` sits outside the saga.
- **Default retries are forever.** My refund never ran until I limited `update_order` with `maximum_attempts`. Refunds stay on unlimited retries on purpose: a compensation shouldn't give up.
- **You catch `ActivityError`, not your own error.** Temporal wraps activity failures, so `except RuntimeError` in the workflow never caught anything.
- **No worker = nothing happens.** A typo crashed my worker and the workflow just sat in "Running". I fixed it, restarted the worker, and it picked up right where it was.
- **Workflow inputs are saved in history.** You can see them in the UI, so never pass things like card numbers; pass a token instead.
- **Sign the raw bytes.** The webhook signature has to be checked against the exact bytes that arrived, and compared with `hmac.compare_digest`, not `==`.
- **Duplicates aren't free.** Sending the same event 10 times started 10 workflows. Temporal can stop that, but only if the workflow ID comes from the event.
- **Pre-release Python bites.** My venv was on a Python 3.14 alpha. Temporal worked, but importing FastAPI segfaulted. Rebuilding the venv on stable Python 3.13 fixed it.
- **Use `start_workflow` in an API.** `execute_workflow` waits until the workflow is done (an approval could take days), so the webhook would time out.

## About me

I'm Yassine, a software engineer who likes understanding how systems behave when things break. This project is part of how I learn: pick a tool, build something real with it, and write down what surprised me along the way.

<!-- TODO: add links -->
<!-- - GitHub: https://github.com/<username> -->
<!-- - LinkedIn: https://linkedin.com/in/<username> -->

## License

MIT
