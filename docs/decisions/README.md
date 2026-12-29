# Decision records

One record for each decision, in a short form of [MADR](https://github.com/adr/madr). To change a decision, add a new record that replaces the old one.

| Record | Decision | State |
|---|---|---|
| [0001](0001-workflow-not-autonomous-agent.md) | Use a workflow, not an autonomous agent | Built |
| [0002](0002-langgraph.md) | Build on LangGraph | Built |
| [0003](0003-one-email-one-thread.md) | Make each email one thread | Built |
| [0004](0004-human-approval-by-default.md) | Require human approval by default | Built |
| [0005](0005-separate-guard.md) | Screen email with a separate guard | Planned |
| [0006](0006-postgres.md) | Store all state in Postgres | Built for checkpoints, planned for status and sends |
| [0007](0007-synchronous-checkpoints.md) | Save each checkpoint before the next step | Planned |
| [0008](0008-custom-retry-rule.md) | Define our own retry rule | Planned |
| [0009](0009-record-sends.md) | Record each send before and after | Planned |
| [0010](0010-replay-in-new-thread.md) | Replay in a new thread with sending off | Planned |
| [0011](0011-own-service.md) | Run our own service, use Agent Server for development | Built, with an Agent Server demo planned |
| [0012](0012-keyword-search.md) | Start with keyword search | Built |
