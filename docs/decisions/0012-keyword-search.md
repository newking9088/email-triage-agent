# 0012: Start with keyword search

Status: Accepted. Built.

## Context

Drafts need relevant documentation. The knowledge base is two short Markdown files.

## Options

- Keyword search in code: chosen.
- Embeddings: match different wording, but add an API call per email and scored no better here.
- A model that picks sections from the full list: found everything on the main set, but added loosely related sections. Its prompt grows with the knowledge base.

## Decision

Search with the intent, topic and summary from the classification step, not the customer's own words. Rare words count more than common ones, and words in a section's title count three times. Return at most two sections, and none below a minimum score.

## Result

The first version counted shared words between the email and each section, and always returned three. We tuned the new version on the main evaluation set, then compared all three once on 22 emails written beforehand, three runs each:

| Search | Relevant section found | Returned sections that are relevant | Nothing returned when nothing fits |
|---|---|---|---|
| First version | 91% | 30% | 24% |
| Now | 100% | 97% | 100% |
| Embeddings (`text-embedding-3-small`) | 89% | 93% | 100% |

`evals/search_eval.py` repeats the test for the current version.

## Consequences

- The summary turns the customer's wording into the vocabulary of the documentation, which is why plain keywords are enough here.
- A wrong intent or summary leads to a wrong search.
- The knowledge base has seven short sections, and one author wrote both it and the test emails. The minimum score depends on the number of sections. With a larger knowledge base, tune it again and compare embeddings again.

## References

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
