# Decisions, and what they cost

> The customer is invented. The measurements, the trade-offs and the mistakes are real.

**1. A person confirms every deadline.**
On the contracts the rules were written on, 27 of 27 confident readings were right. On unseen ones it was 10 of 15. We dropped the plan to put confident readings straight on the calendar.
*Cost:* someone looks at about a third of the contracts. *We'd change it if:* 100 confident readings in a row are confirmed without a correction. The "How good is it?" page counts this.

**2. Rules first, a language model second.**
The brief assumes a security team that won't let contract text leave the network, because many won't. The rules run offline. Claude is built in as a second reader, switched off, and gets only a few passages when it's on.
*Cost:* the rules miss unusual wording. *Honest gap:* the Claude reader is tested with a stand-in and hasn't been run on the real API, so we have no accuracy for it.

**3. Every value needs its sentence.**
A value without an exact quote from the contract is thrown away, whoever read it.
*Cost:* some right answers are lost when a model rewords its quote.

**4. The earlier date wins.**
If a clause can be read two ways, we use the earlier deadline. A day early costs nothing. A day late costs another term.

**5. Two people for every notice, checked in the database as well.**
The app refuses a second click by the same person, and so does a database constraint.
*Cost:* a team of two can't act when one is away. The runbook covers this.

**6. The check is part of the change.**
"Is it still waiting?" and "mark it approved" are one `UPDATE`. An earlier project of mine did them in two steps, and six people approving at once ran one action six times.

**7. Messages go through an outbox.**
The letter is saved in the same transaction as the approval, and sent by a worker. If the worker dies after sending and before noting it, the letter goes again with the same key, and the gateway drops the repeat.
*Cost:* the gateway has to honour the key. That has to be agreed with the customer's IT team in week one.

**8. PostgreSQL for everything.**
Queue, audit log and data live in one database that the customer already runs and backs up.
*Cost:* it wouldn't suit millions of contracts. They have 510.

**9. Kustomize, not Helm.**
One customer, two environments. Helm earns its keep when many customers need different settings.

**10. A small image and no GPU.**
The finder is a linear model. A transformer might find a few more effective dates (86% in the top 3), but the renewal clause is already found every time, and that is the one that matters.
