# Design questions

Answer these before building an agent. The answers below are for this project.

1. **Does it need an agent?**
   No. The steps are known, so it is a workflow with model calls inside ([0001](decisions/0001-workflow-not-autonomous-agent.md)).
2. **What is the worst action it can take, and who approves it?**
   Sending a wrong reply about money or account access. A person approves every reply by default ([0004](decisions/0004-human-approval-by-default.md)).
3. **Which inputs are untrusted?**
   Email content, web results, and model output based on either.
4. **What is one unit of work?**
   One email, which is one thread ([0003](decisions/0003-one-email-one-thread.md)).
5. **What must survive a crash?**
   The original email, the model output already paid for, and the reviewer's decision ([0006](decisions/0006-postgres.md), [0007](decisions/0007-synchronous-checkpoints.md)).
6. **Which steps have side effects, and can they run twice safely?**
   Opening a ticket and sending a reply. The ticket ID comes from the email, so a repeat gives the same ticket. Each send is recorded before and after, and an unknown result goes to a person ([0009](decisions/0009-record-sends.md)).
7. **For each step, which errors are retried, which need a person, and which stop the run?**
   See [Errors](architecture.md#errors) and [0008](decisions/0008-custom-retry-rule.md).
8. **What does good mean, which error is worst, and what score blocks a release?**
   The worst error is a risky reply sent without review. The target is zero in the evaluation set. The target is met today. The evaluation exits with an error when a target is missed. It is started by hand, so it does not block a merge. See [Quality targets](architecture.md#10-quality-targets).
9. **How do you find out why one email went wrong last Tuesday?**
   Open **Steps** on the review page, or its LangSmith trace if tracing was on. Then replay it from the step that went wrong ([0010](decisions/0010-replay-in-new-thread.md)).
10. **What data leaves the system, and how long is it kept?**
    OpenAI receives the email. LangSmith receives masked traces when enabled and keeps them for 14 days on the free plan. Tavily receives the topic when enabled. Checkpoints stay in Postgres until you delete them.
