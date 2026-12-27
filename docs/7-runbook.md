# Runbook

For whoever is on call and has never seen this system.

**What it is:** a web app, a worker that sends messages, a daily job that queues reminders, and one PostgreSQL database. Everything that matters is in the database.

**If you only do one thing:** if it's down for long, export the calendar from the last backup and send it to procurement. Deadlines don't wait for us.

## Alerts

### DeadlineVeryNearAndNotDecided (page)
A confirmed contract has a deadline within 14 days and no approved decision. This is a business problem. Call the head of procurement. If one of the two people is away, an approver from finance can take their place: add them to `USERS` and restart the web pods.

### LettersNotGoingOut (page)
1. `SELECT key, attempts, last_error, next_try FROM outbox WHERE sent_at IS NULL;`
2. `connection refused` or a timeout: the mail gateway is down. Call IT. Messages wait and go out by themselves.
3. No `last_error` and `attempts = 0`: the worker isn't running. `kubectl rollout restart deployment/worker`
4. A deadline is today: take the letter from the Decisions page and email it by hand.

To try again at once: `UPDATE outbox SET next_try = now() WHERE sent_at IS NULL;` It's safe, because the gateway drops repeats.

### DeadlineNearAndNobodyChecked (ticket)
Tell procurement how many. The app already lists them first.

### ErrorsForUsers (page)
1. `/readyz` says 503: the database can't be reached. Check it first.
2. Started with a release: go back to the previous image tag.
3. Otherwise find the failing route in the logs. Each answer carries an `X-Request-ID` that is also in the log.

### NoDataFromRenewalDesk (page)
No web pod is answering. `kubectl get pods`, then `kubectl describe pod`.

## Jobs you'll do

**Release:** delete the old `migrate` job, set the new image tag, `kubectl apply -k deploy/kubernetes/production`. Migrations take a lock, so running two at once is safe.

**Restore:** restore the database, run `python -m renewal_desk audit`, then start the worker. Letters sent after the backup may go out again with the same key.

**Add contracts:** upload them in the app through `POST /api/contracts`, or load a folder. The same contract is never added twice from the same file name.

**Daily reminder didn't run:** `kubectl create job --from=cronjob/remind remind-now`. Running it twice does nothing extra.

**Is the history intact?** `python -m renewal_desk audit` names the first broken line. If there is one, stop, keep a copy of the database, and call security.
