"""Spot answers that drift into the wrong language (Spanish <-> Catalan, the easy pair to confuse).

Not a language detector: it only looks for common words that exist in one language and not the
other. Two different markers are needed, because a single one can come from a proper name
("Universitat Rovira i Virgili" in a Spanish answer).
"""

from __future__ import annotations

import re

# Words that give the other language away: Catalan-only words in a Spanish answer, and the reverse.
FOREIGN_WORDS = {
    "es": {"amb", "els", "i", "següents", "següent", "també", "però", "aquesta", "aquest", "seva", "seus", "fins"},
    "ca": {"y", "con", "las", "los", "también", "pero", "sus", "está", "muy"},
}
MIN_MARKERS = 2


def wrong_language(answer: str, language: str) -> list[str]:
    """The other language's words found in an answer meant to be in `language` ([] = fine).
    Only "es" and "ca" are checked."""
    found = sorted(set(re.findall(r"\w+", answer.lower())) & FOREIGN_WORDS.get(language, set()))
    return found if len(found) >= MIN_MARKERS else []
