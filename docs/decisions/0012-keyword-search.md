# 0012: Start with keyword search

Status: Accepted. Built.

## Context

Drafts need relevant documentation. The knowledge base is two short Markdown files.

## Options

- Keyword search in code: chosen.
- Vector search: finds different wording, but adds embeddings and a store without evidence of a need.
- Put every document in the prompt: works at this size, but not for a real knowledge base.

## Decision

Match words between the email and each section, and return the top three.

## Consequences

- It can return unrelated sections. This was seen for an export problem.
- Retrieval is not measured yet. If its score is poor, revisit this decision.

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
