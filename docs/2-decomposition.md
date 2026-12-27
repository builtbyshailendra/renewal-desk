# Taking the problem apart

"Tell us before contracts renew" hides six problems. Each one has a different best tool, and only one of them needs any machine learning.

| Step | Question | Tool | Why not something bigger | Measured |
|---|---|---|---|---|
| 1. Find | Which few sentences matter? | Small linear model, trained on lawyers' marks | It is 0.6 MB, runs offline, reads 510 contracts in 8 seconds, and can say which words made it choose | Renewal clause in the top 3: 64 of 64 unseen |
| 2. Read | What do they say? | Rules; Claude as an optional second reader | The rules cost nothing and never leave the network. They are also the weak step | Notice period right: 28 of 32 unseen |
| 3. Doubt | What could be wrong here? | Rules that look for trouble | A wrong date that looks sure is the worst outcome | Sure and right: 10 of 15 at first, 16 of 17 after fixes |
| 4. Calculate | Which day is it? | Plain arithmetic | A model has no business doing date sums | Python and the web app agree on shared test cases |
| 5. Decide | Do we want to keep it? | Two people | It's their money and their supplier | Eight people approving at once send one letter |
| 6. Act | Who gets told? | Outbox and a worker | A letter that is lost or sent twice does real harm | Tested with the gateway down and four workers at once |

## How a contract moves

```mermaid
flowchart LR
  A[Contract text] --> B[Find: 5 questions,<br/>3 passages each]
  B --> C[Read: values<br/>with quotes]
  C --> D[Doubt: what a person<br/>should check]
  D --> E{Renews by itself,<br/>or unclear?}
  E -- no --> F[Listed. One in ten<br/>gets a spot check]
  E -- yes --> G[A person confirms<br/>or corrects]
  G --> H[Deadline worked out,<br/>step by step]
  H --> I[One person proposes]
  I --> J[Another approves]
  J --> K[(Outbox)] --> L[Mail gateway]
  H --> M[Reminders: 30, 14, 7, 1 days] --> K
```

## The order to deliver it in

1. **The list with nothing read.** 510 contracts, all "to review". Useless on its own, but it proves the login, the database and the deployment in the first week.
2. **The clause next to a form.** From here on, a person works faster than with a PDF, even if every reading is wrong.
3. **The readings and the doubts.**
4. **Decisions, letters and reminders.**

Each step is useful alone, so stopping early would still leave the customer with something.
