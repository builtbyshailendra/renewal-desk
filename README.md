# Renewal Desk

[![ci](https://github.com/builtbyshailendra/renewal-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/builtbyshailendra/renewal-desk/actions/workflows/ci.yml)

**Finds the last day you can stop a contract from renewing itself, shows the sentence that proves it, and makes two people agree before a letter goes out.**

A complete forward deployed engagement: discovery, decomposition, a working service, an honest measurement, a rollout plan and a handover. **[Try it in your browser.](https://builtbyshailendra.github.io/renewal-desk/)**

![The year ahead: every deadline on one strip](docs/img/year.jpg)

> **What's real and what isn't.** The 510 contracts are real and public, and lawyers marked their clauses ([CUAD](https://www.atticusprojectai.org/cuad), CC BY 4.0). Every measurement below comes from running this code on them. The customer, Northmoor Group, and its owners, register and money are invented. No customer has used this. Built pairing with Claude Code.

## The problem

Northmoor bought four companies and inherited 510 contracts, 4.1 million words. Many renew by themselves unless somebody sends notice in time. Nobody knows which one is next.

## The result that changed the design

I split the contracts before writing any rules, wrote down the right answers for the locked part, froze the code, and ran it once.

| When the system was sure of a deadline, was it right? | |
|---|---|
| Contracts the rules were written on | 27 of 27 |
| **Contracts it had never seen, first try** | **10 of 15** |
| The same contracts, after fixing what went wrong | 16 of 17 |

A demo would have shown the first line. The second line is why **a person confirms every deadline**, and why the system spends its effort on saying what it *isn't* sure about.

What it does well is finding the clause: on unseen contracts, the one the lawyers marked was in its top three **64 times out of 64**. So a reviewer reads about 100 highlighted words where the contract has 5,000. Full numbers: [evals/results.md](evals/results.md).

![One contract: the evidence on the left, the answer and how it was worked out on the right](docs/img/contract.jpg)

## How it works

```mermaid
flowchart LR
  A[510 contracts] --> B[Find the clause<br/>0.6 MB model, offline]
  B --> C[Read it<br/>rules, Claude optional]
  C --> D[Say what's doubtful]
  D --> E[A person confirms]
  E --> F[Work out the date<br/>plain arithmetic]
  F --> G[One proposes,<br/>another approves]
  G --> H[(PostgreSQL<br/>outbox + audit log)]
  H --> I[Letter and reminders]
```

- **No contract text leaves the network** unless the customer turns the Claude reader on.
- **Every value carries an exact quote.** No quote, no value.
- **No model does date sums.** The same test cases check the Python and the web version.
- **Two people clicking at once can't both win.** Tested with eight at a time on a real database.
- **An approved letter isn't lost** if the mail gateway is down or the worker dies. If it has to be sent again, it carries the same key, so the gateway can drop the repeat.

## Try it

**In one command** (needs Docker), then open http://localhost:8000 and sign in as `ana` or `ben`, password `demo`:

```bash
docker compose up --build
```

**Without a database:** the [demo](https://builtbyshailendra.github.io/renewal-desk/) is one HTML file with the real readings inside. It also opens from your disk, even offline, if you build it yourself.

```bash
cd web && npm ci && npm run build:demo && open demo/demo.html
```

**Check my numbers:**

```bash
pip install -r requirements-dev.txt
git clone --depth 1 https://github.com/TheAtticusProject/cuad /tmp/c && unzip -q /tmp/c/data.zip -d cuad
PYTHONPATH=src python evals/run.py cuad --gate
```

## The engagement

| Paper | What it answers |
|---|---|
| [Discovery](docs/1-discovery.md) | What did they ask for, what did they need, and how will we know it worked? |
| [Decomposition](docs/2-decomposition.md) | What are the six problems inside this one, and which needs a model? |
| [Decisions](docs/3-decisions.md) | What did we choose, what did it cost, and what would change our mind? |
| [Rollout](docs/4-rollout.md) | Which gates have to be met, and when do we stop? |
| [Value](docs/5-value.md) | What is measured, and what is a guess? |
| [Security](docs/6-security.md) | Where does the contract text go, and what's still open? |
| [Runbook](docs/7-runbook.md) | What do I do at 3 a.m.? |
| [Handover](docs/8-handover.md) | What does each person need to know, and what comes next? |

## What has been run, and what hasn't

| | |
|---|---|
| 61 Python tests on PostgreSQL 16, 9 deadline cases in the web app | Pass |
| The whole service in containers: two web copies, worker, mail stand-in, used by two people in Chrome | Works. No root rights, read-only disk |
| All 510 contracts read and filed | 8 seconds on two CPU cores |
| The contract list, 510 rows | 40 ms alone, 477 ms at worst for 95 of 100 calls with 10 people at once |
| Kubernetes files for pilot and production | Valid against the Kubernetes schemas. **Never deployed to a cluster** |
| Alerts | Tested with promtool |
| The Claude reader | Tested with a stand-in. **Never run on the real API** |
| `docker compose up` from an empty machine | Runs in GitHub Actions on every push, up to the letter at the mail stand-in |
| Sign-in through a customer's own provider | **Not built** |

## Limits

- English only, and only text. A scan without text is refused with a reason.
- Amendments go to a person, but aren't linked to the contract they change.
- 42 of the 195 locked contracts renew by themselves. That's enough to change a design, not enough for a precise percentage.
- I wrote the answer key myself from the lawyers' marks. They marked the sentences, not the values.
- This is not legal advice, and the letters are drafts for a lawyer.

## Licences

The code is MIT. The contract text and lawyers' marks used in `web/src/demo-data.json`, `evals/` and the names in `data/` come from CUAD v1 by The Atticus Project, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). I cut the text into passages and added my own answers.

## Where things are

| Path | What |
|---|---|
| `src/renewal_desk/` | `finder` (which sentences), `reader` (what they say), `terms` (which day), `service` (who may do what), `api`, `worker`, `register` |
| `web/` | React app, and the browser demo |
| `evals/` | The locked answers, the first run, the current results and the script |
| `tests/` | Reading traps, rules under pressure, a two-person browser run |
| `deploy/` | Kubernetes for pilot and production, alerts and their tests |
| `scripts/` | Trains the finder, and makes the messy register and the demo data |
