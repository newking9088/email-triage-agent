"""Score document search on its own, without LangSmith. Needs only OPENAI_API_KEY.

uv run --env-file .env python evals/search_eval.py
"""

import argparse
import os
from concurrent.futures import ThreadPoolExecutor

from dataset import EXAMPLES, SEARCH_HOLDOUT
from langchain_openai import ChatOpenAI

from email_agent import agent


def score(results: list[tuple[set, set]]) -> dict[str, float]:
    """Compare (expected, found) section titles."""
    needed = [(expected, found) for expected, found in results if expected]
    returned = [len(expected & found) / len(found) for expected, found in results if found]
    empty = [not found for expected, found in results if not expected]
    return {
        "relevant section found": sum(e <= f for e, f in needed) / len(needed),
        "returned sections that are relevant": sum(returned) / len(returned) if returned else 0.0,
        "nothing returned when nothing fits": sum(empty) / len(empty),
    }


def find(email: str) -> set[str]:
    """Classify and search as the workflow does, and return the section titles."""
    state = {"email_content": email}
    state |= agent.classify_intent(state)
    return {text.splitlines()[0] for text in agent.search_documentation(state)["search_results"]}


def main() -> None:
    """Print the scores for one set of emails."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--main", action="store_true", help="use the main set, not the held-out one")
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    os.environ.pop("TAVILY_API_KEY", None)
    os.environ["LANGSMITH_TRACING"] = "false"
    agent.llm = ChatOpenAI(model=agent.MODEL, timeout=30)

    cases = SEARCH_HOLDOUT
    if args.main:
        cases = [(item.email, item.sections) for item in EXAMPLES if item.sections is not None]
    cases = list(cases) * args.repetitions
    with ThreadPoolExecutor(12) as pool:
        found = list(pool.map(find, [email for email, _ in cases]))
    pairs = [(set(sections), titles) for (_, sections), titles in zip(cases, found, strict=True)]
    for (email, _), (expected, titles) in zip(cases, pairs, strict=True):
        if expected != titles:
            print(f"  {email[:60]!r} expected {sorted(expected)} got {sorted(titles)}")
    print(f"{len(cases)} runs")
    for name, value in score(pairs).items():
        print(f"  {name}: {value:.0%}")


if __name__ == "__main__":
    main()
