"""Search the Markdown knowledge base, and optionally the web."""

import json
import logging
import math
import os
import re
import urllib.request
from collections import Counter
from pathlib import Path

TAVILY_URL = "https://api.tavily.com/search"

logger = logging.getLogger(__name__)

# Chosen on the evaluation emails. Check it again when the knowledge base grows, because scores
# rise with the number of sections.
MIN_SCORE = 5.0

KNOWLEDGE_BASE = Path(__file__).parent / "knowledge_base"

STOPWORDS = frozenset(
    "a about an and are as at be been but by can could do does for from get had has have "
    "how i if in is it its me my not of on or our please so that the their them there this "
    "to us was we were what when where which will with would you your".split()
)


def _terms(text: str) -> set[str]:
    """Lowercase words without stopwords, with a plural "s" removed."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {
        word[:-1] if len(word) > 3 and word.endswith("s") else word
        for word in words
        if word not in STOPWORDS
    }


def _sections(directory: Path) -> list[str]:
    """Split every Markdown file into its second-level sections."""
    sections = []
    for path in sorted(directory.glob("*.md")):
        parts = re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
        sections.extend(part.strip() for part in parts[1:])
    return sections


def search(
    query: str,
    directory: Path = KNOWLEDGE_BASE,
    limit: int = 2,
    minimum: float = MIN_SCORE,
) -> list[str]:
    """Return the sections that match the query best, or nothing if none matches well.

    A rare word counts more than a common one, and a word in a section's title counts three times.
    """
    sections = _sections(directory)
    bodies = [_terms(section) for section in sections]
    frequency = Counter(word for body in bodies for word in body)
    wanted = _terms(query)

    def weight(words: set[str]) -> float:
        return sum(math.log(1 + len(sections) / frequency[word]) for word in words & wanted)

    scored = [
        (weight(body) + 2 * weight(_terms(section.splitlines()[0])), section)
        for body, section in zip(bodies, sections, strict=True)
    ]
    matches = sorted((item for item in scored if item[0] >= minimum), key=lambda item: -item[0])
    return [section for _, section in matches[:limit]]


def web_search(query: str, limit: int = 3) -> list[str]:
    """Return web results from Tavily, or nothing when TAVILY_API_KEY is not set."""
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key or not query.strip():
        return []
    request = urllib.request.Request(
        TAVILY_URL,
        data=json.dumps({"query": query, "max_results": limit}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            results = json.load(response)["results"]
    except (OSError, ValueError, KeyError):
        logger.warning("Web search failed; continuing without it", exc_info=True)
        return []
    return [
        f"Web result, not verified ({item['url']}):\n{item['content'][:1000]}" for item in results
    ]
