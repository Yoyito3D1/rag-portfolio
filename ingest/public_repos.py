"""Allow-list check for data/profile/projects.md: a published project must point to public code.

See ingest/tests/test_public_repos.py for why this is an allow-list and not a deny-list.
"""

from __future__ import annotations

import re

from ingest.chunking import split_sections

GITHUB_USER = "Yoyito3D1"
REPO_LINK = re.compile(rf"https://github\.com/{GITHUB_USER}/[\w.-]*[\w-]")


def repo_links(text: str) -> list[str]:
    """Every link to one of Jon's GitHub repositories, in order."""
    return REPO_LINK.findall(text)


def unlinked_projects(markdown: str) -> list[str]:
    """Heading paths of project sections (level 2 and deeper) that link no repository of Jon's."""
    return [heading for heading, body in split_sections(markdown) if " > " in heading and not repo_links(body)]
