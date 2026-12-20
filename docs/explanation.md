# Temporal: what, why, who

## What is Temporal?

Temporal is a tool that makes sure your code **finishes what it started**, even when things break.

You write normal code, like "charge the card, update the order, send the receipt". Temporal records each step as it completes. If the server crashes after step 1, Temporal brings the code back and **continues from step 2**. It doesn't start over, and it doesn't forget where it was.

They call this **durable execution**: the code's progress survives crashes.

It has two parts:

- **Temporal Server** remembers the history of every run. It's like a save file in a video game.
- **Workers** are your own programs that run your code. They use a Temporal **SDK**, the library you install.

## Why use it?

Real systems fail all the time: servers restart, networks time out, other services go down. Without Temporal, you protect against this yourself with:

- retry loops
- "status" columns in the database (`pending`, `charged`, `done`...)
- cron jobs that find stuck work and fix it
- queues, locks and timeouts

That plumbing gets messy and buggy. Temporal handles it for you:

- **Automatic retries** with timeouts
- **Picks up where it left off** after a crash
- **Waits for a long time** cheaply ("wait 3 days, then send a reminder")
- **Waits for people** ("pause until a manager approves")
- **Shows every run** in a web UI, so you can see exactly what happened

## What is it used for?

Any process with **several steps that must all finish**, for example:

- Payments and money transfers
- Order processing (pay → ship → notify)
- Signing up new users (create account → send email → remind after 3 days)
- Infrastructure jobs (create a server → set it up → health check)
- AI agents that run long chains of steps

Rule of thumb: if "it crashed halfway" would be a real problem, Temporal fits.

## Who uses it?

- **Origin:** its creators first built an earlier version called **Cadence** at Uber, to run Uber's own backend processes. They started Temporal as a company in 2019 and made it open source.
- **Companies using it** include Netflix, Stripe, Snap, Coinbase, Datadog and HashiCorp. Many startups use it too.
- **Developers** write their code with Temporal's SDKs in Go, Java, Python, TypeScript, .NET, Ruby and PHP.
- **Ways to run it:** host it yourself for free (it's open source), or pay for **Temporal Cloud**, where they host the server for you.

## One-line summary

Temporal lets you write multi-step processes as plain code, and it makes sure they **always finish correctly**, even through crashes, retries and long waits.

This payments project is a textbook example: a payment should never be lost halfway or charged twice.
