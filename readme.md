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
Payment provider ──► FastAPI webhook (planned) ──► PaymentWorkflow (one per payment)
                     │                              │
                     │ verify signature             ├─ charge_payment   retries until success
                     │ start workflow               ├─ update_order     max 2 attempts
                     │                              │    └─ on failure: refund, then fail the workflow
                     │                              └─ send_receipt     retries until success
```

1. **Charge:** `charge_payment` charges the customer and returns a charge ID. It retries until it succeeds. If the charge never goes through, there is nothing to undo.
2. **Update order:** `update_order` marks the order as paid. It gets at most 2 attempts, and `InvalidOrderError` is non-retryable, so it fails right away.
3. **Saga compensation:** if `update_order` fails for good, the workflow runs `refund` (which retries until it succeeds, because a compensation must not give up). It then raises an `ApplicationError`, so the workflow shows as **Failed** in the UI with a clear reason.
4. **Receipt:** `send_receipt` runs only after the order is updated. It is outside the saga on purpose: a failed email should never refund a payment.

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

- Python 3.14, [Temporal Python SDK](https://github.com/temporalio/sdk-python)
- Temporal CLI dev server (local Temporal server + web UI)
- FastAPI (planned, for the webhook endpoint)

## Project structure

```
.
├── app/
│   ├── workflows.py         # PaymentWorkflow (deterministic orchestration + saga)
│   ├── activities.py        # charge, update order, send receipt, refund (simulated)
│   ├── models.py            # PaymentParams dataclass passed to activities
│   ├── custom_exception.py  # InvalidOrderError (non-retryable)
│   ├── worker.py            # Temporal worker
│   └── api.py               # FastAPI webhook endpoint (planned)
├── scripts/
│   └── send_events.py       # starts a PaymentWorkflow directly
├── docs/
│   ├── explanation.md       # what Temporal is, why and who uses it
│   └── notes.md             # my learning notes
└── requirements.txt
```

## Run it locally

```bash
# 1. Start the Temporal dev server (UI at http://localhost:8233)
temporal server start-dev

# 2. Install dependencies
python -m venv venv-temporal && source venv-temporal/bin/activate
pip install -r requirements.txt

# 3. Start the worker (separate terminal)
cd app && python worker.py

# 4. Start a payment workflow (separate terminal, from the project root)
python scripts/send_events.py
```

Then open the workflow in the Temporal UI to see each activity, its attempts and any failures.

## Try the failure cases

**Retries:** run `send_events.py` a few times. With a 30% failure rate on `charge_payment`, some runs show failed attempts in the worker logs and the UI, followed by an automatic retry that succeeds. There is no retry code in the project; Temporal handles it.

**Saga rollback:** temporarily set the failure rate in `update_order` to `1.0`. The UI shows 2 failed attempts, then `refund` runs, then the workflow is marked Failed with "order update failed, payment refunded".

**Crash recovery:** start a payment, and once `charge_payment` has completed, kill the worker (`Ctrl+C`) during `update_order`. Start the worker again: the workflow resumes from `update_order` without charging again.

## Roadmap

- [x] `PaymentWorkflow` with charge, update order and receipt
- [x] Retry policies, non-retryable errors and timeouts
- [x] Saga compensation (refund when the order update fails)
- [ ] FastAPI webhook: one endpoint that verifies the provider's HMAC signature and starts the workflow, using the event ID as the workflow ID so duplicate events are processed once
- [ ] Human approval: payments above a threshold wait for an `approve` or `reject` signal
- [ ] Idempotency keys on `charge_payment`, so a retried activity can never double-charge
- [ ] Tests with Temporal's time-skipping test environment, plus replay tests against saved histories

## What I learned

- **Temporal retries for you.** First run, `charge_payment` failed and Temporal just retried it until it worked. Zero retry code from me.
- **Workflow = the recipe, activities = the steps.** The workflow decides everything: what runs, in what order, what to do on failure. The client only sends the input data.
- **Activities do the I/O, workflows stay deterministic.** `random` and `asyncio.sleep` are fine in activities, never in the workflow, because Temporal replays workflow code after a crash.
- **Not every failure is equal.** Charge fails → stop. Order update fails → refund (saga). Email fails → don't refund someone because an email failed, so `send_receipt` sits outside the saga.
- **Default retries are forever.** My refund never ran until I limited `update_order` with `maximum_attempts`. Refunds stay on unlimited retries on purpose: a compensation shouldn't give up.
- **You catch `ActivityError`, not your own error.** Temporal wraps activity failures, so `except RuntimeError` in the workflow never caught anything.
- **No worker = nothing happens.** A typo crashed my worker and the workflow just sat in "Running". I fixed it, restarted the worker, and it picked up right where it was.
- **Workflow inputs are saved in history.** You can see them in the UI, so never pass things like card numbers; pass a token instead.
- **Use `start_workflow` in an API.** `execute_workflow` waits until the workflow is done (an approval could take days), so the webhook would time out.

## About me

I'm Yassine, a software engineer who likes understanding how systems behave when things break. This project is part of how I learn: pick a tool, build something real with it, and write down what surprised me along the way.

<!-- TODO: add links -->
<!-- - GitHub: https://github.com/<username> -->
<!-- - LinkedIn: https://linkedin.com/in/<username> -->

## License

MIT
