# 0011: Run our own service, use Agent Server for development

Status: Accepted. Built.

## Context

The workflow needs an API and a review page that any reader can run at no cost beyond the model.

## Options

- Our own FastAPI service: chosen. It needs only Docker and an OpenAI key.
- LangSmith Agent Server: adds threads, background runs, schedules, webhooks and streaming. The self-hosting guide lists a license key, and the pricing page shows no Agent Server on the free plan.
- Both in production: two ways to run the same work.

## Decision

FastAPI serves the application. `langgraph dev` runs the same graph in Agent Server for debugging in Studio. A [script](../../scripts/agent_server_demo.py) shows its API.

## Consequences

- We write our own locking, retries and status, which Agent Server would partly provide.
- Agent Server supplies its own checkpointer, so the graph is defined without one and works in both.
- With a paid plan, revisit this decision.

## References

- LangSmith, [Agent Server](https://docs.langchain.com/langsmith/agent-server)
- LangSmith, [Self-host standalone servers](https://docs.langchain.com/langsmith/deploy-standalone-server)
- LangSmith, [Local server](https://docs.langchain.com/langsmith/local-server)
- LangSmith, [Pricing](https://www.langchain.com/pricing)
