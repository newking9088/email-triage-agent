"""Keyword search over the Markdown knowledge base."""

import re
from pathlib import Path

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


def search(query: str, directory: Path = KNOWLEDGE_BASE, limit: int = 3) -> list[str]:
    """Return the sections sharing the most words with the query, best first."""
    wanted = _terms(query)
    scored = [(len(wanted & _terms(section)), section) for section in _sections(directory)]
    matches = sorted((item for item in scored if item[0]), key=lambda item: -item[0])
    return [section for _, section in matches[:limit]]
