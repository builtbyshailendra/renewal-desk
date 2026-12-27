# Rollout

Eight weeks, with a gate after each stage. A gate that isn't met stops the rollout; it doesn't get explained away.

> This is the plan. The customer is invented, so nobody has been through it. What has been run is listed in the README.

| Stage | Weeks | What happens | Gate to move on |
|---|---|---|---|
| Side by side | 1 to 2 | Procurement checks 40 contracts by hand. The app reads the same 40, and nobody sees its answers until both are done | Finds every renewal that people found, or flags it |
| Pilot | 3 to 6 | Two people review the 180 contracts that need a look, soonest first. Letters go to legal, who send them by hand | No confirmed deadline is later found to be wrong. Median review under 4 minutes |
| Live | 7 to 8 | All 510 done. Reminders and alerts on. The gateway sends the letters | Zero deadlines passed without a decision for two weeks |
| Handover | 8 | The customer's team runs a release and a restore without us | They did it from the runbook alone |

## Acceptance script

Procurement runs this with us watching and saying nothing.

1. Sign in. Which contract has the next deadline? What does it cost?
2. Open it. Find the sentence that sets the notice period without scrolling.
3. Change the notice period from 30 to 60 days. Does the date move the way you expect?
4. Confirm it, propose a notice, then try to approve your own proposal. *It must refuse.*
5. Have a colleague approve it. Read the letter. Would you send it?
6. Open a contract with doubts. Do the doubts tell you what to check?
7. Both open the same contract and confirm at the same time. *One of you must be told to look again.*
8. Find a contract that isn't in the register. Can you tell who should own it?

## When to stop

- A deadline that a person confirmed turns out wrong because the screen misled them. Stop, fix the screen, and check every confirmed contract with the same doubt.
- Reviewers keep more than 95% of readings but take under 30 seconds each. They may be clicking without reading. Plant five wrong readings and see whether they are caught.

## Going back

Each release is one image. Going back is the previous image tag. The database only ever gains tables and columns, so the previous version still works on it.
