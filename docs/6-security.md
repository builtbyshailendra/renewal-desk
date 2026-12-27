# Security review

Written for the customer's security team, in the order they usually ask.

## Where does our contract text go?

| Setting | Contract text goes to | Default |
|---|---|---|
| `READER=rules` | Your database. Nowhere else | Yes |
| `READER=claude` or `both` | A few passages of each contract also go to the Anthropic API | No |

With the default, the network policy blocks everything except DNS, the database and the mail gateway. Turning Claude on needs a setting, a key and a network rule, so it can't happen by accident. Logs hold who asked for what, never what a contract says.

## Who can do what?

| | Look | Confirm, propose, upload | Approve |
|---|---|---|---|
| Reader | yes | | |
| Reviewer | yes | yes | |
| Approver | yes | yes | yes, but not their own proposal |

The pilot uses names and passwords from a secret. **Production should use your own sign-in (OIDC). That isn't built yet.**

## What could go wrong

| Threat | What stops it | Tested |
|---|---|---|
| A contract contains instructions for an AI | The rules don't follow text. Claude's answer only fills a form, each value needs an exact quote, the date is calculated in code, and a person confirms | Yes, with a planted instruction |
| One person ends a contract alone | Two people, enforced by the app and a database constraint | Yes |
| Someone changes a reading after the letter was written | The approval checks the version and refuses | Yes |
| Someone edits the history | The audit log can't be changed through the app, and each line carries the hash of the one before | Yes, by tampering with it |
| A stolen session | It ends after eight hours and lives only in the page's memory | Partly |
| A hostile upload | 10 MB limit, PDF and text only, no root rights, read-only disk | Partly. No virus scan |
| Password guessing | Each wrong try is slowed down | **No lockout yet** |

An administrator with full database rights can still rewrite the whole audit log and all its hashes. If that matters to you, send the latest hash somewhere else every day.

## Still open before production

1. Sign-in through the customer's own provider, with groups for the three roles.
2. Lockout after repeated wrong passwords. It goes away with point 1.
3. A signed image and a list of what's inside it.
4. A penetration test by someone who didn't build it.
