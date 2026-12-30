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

- In the [baseline](../../evals/baseline.json), it found every relevant section in 82% of runs, but only 18% of the sections it returned were relevant.
- After the prompt changes those numbers are 87% and 39%. On the two held-out emails that have a relevant section, it was found in 1 of 6 runs.
- Next step: require a stronger match, and measure again before considering vector search.

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
