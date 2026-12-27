# Handover and product feedback

> A plan for an invented customer. The product feedback comes from really building this.

## What each person needs to know

**Reviewers, 30 minutes with their own contracts**
- Yellow is the evidence. If the yellow doesn't say it, the value is wrong, however sure the page looks.
- Read the doubts first.
- "Last day to say no" is the day notice must *arrive*. Check how the contract wants it sent.
- Exercise: five contracts, one with a wrong value we planted. Everyone should find it.

**Approvers, 15 minutes**
- You approve the letter, not just the idea. Read the clause it quotes.

**Budget owners, one page**
- You'll get a message 30, 14, 7 and 1 days before. It stops when a decision is approved.

**IT, two hours**
- Do a release, a rollback and a restore from the [runbook](7-runbook.md) while we watch.

## What we'd build next, in order

1. **Link amendments to their contract.** Today they are flagged and a person has to look up the original.
2. **Sign-in through the customer's own provider.**
3. **How notice must be sent.** Some contracts want registered post. The app shows the clause but doesn't read this part.
4. **Run Claude as the second reader** on the pilot's confirmed contracts, and compare.
5. **A second question: "who has to agree if we sell this company?"** The same finder gets 216 of 221 anti-assignment clauses into its top three in cross-validation, so this is mostly a new form.

## Feedback for the product team

Things we had to build here that any customer would need:

| We built | It would help everyone if |
|---|---|
| A check that each quote is really in the source | the model's quotes came with positions |
| Two readers that must agree | comparing two answers field by field were built in |
| A page that counts what reviewers correct | every review step fed an evaluation set by itself |
| Matching a messy spreadsheet, refusing to guess | import tools returned "not sure" as a normal answer |
| A first-contact test on locked data | evaluation tools warned when a test set has been used before |
