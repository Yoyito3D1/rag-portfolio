"""Fitness function: only projects with PUBLIC code are published.

Jon also has private repositories. Their names and internals must not reach data/profile/,
worker/src/index.json or the explainer page. A deny-list would itself publish those names, so
this is an allow-list instead: every project in projects.md must link to one of Jon's GitHub
repositories, and every linked repository must open for an anonymous visitor (private ones 404).
"""

import os
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from ingest.public_repos import GITHUB_USER, repo_links, unlinked_projects

PROFILE_DIR = Path(__file__).resolve().parents[2] / "data" / "profile"
PROJECTS = PROFILE_DIR / "projects.md"


@pytest.mark.skipif(not PROJECTS.exists(), reason="no data/profile/projects.md (e.g. the sample profile)")
def test_every_published_project_links_its_repo():
    assert unlinked_projects(PROJECTS.read_text(encoding="utf-8")) == []


def _all_profile_links() -> list[str]:
    return sorted({url for path in PROFILE_DIR.glob("*.md") for url in repo_links(path.read_text(encoding="utf-8"))})


@pytest.mark.parametrize("url", _all_profile_links())
def test_linked_repos_are_public(url: str):
    """Needs network. Anonymous request, no token: a private repo answers 404."""
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "rag-portfolio-ci"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    except urllib.error.URLError as error:  # no network / proxy / local TLS trouble: not evidence either way
        if os.environ.get("CI"):
            raise  # CI always has network, so there it must not pass silently
        pytest.skip(f"could not reach GitHub: {error.reason}")
    assert status == 200, f"{url} is not publicly visible (HTTP {status}); remove the project or make the repo public"


def test_repo_links_finds_github_repos():
    text = f"Code: https://github.com/{GITHUB_USER}/one-repo and https://github.com/{GITHUB_USER}/Other.Repo."
    assert repo_links(text) == [
        f"https://github.com/{GITHUB_USER}/one-repo",
        f"https://github.com/{GITHUB_USER}/Other.Repo",
    ]


def test_unlinked_projects_flags_sections_without_a_repo():
    markdown = (
        "# Projects\n\nIntro.\n\n"
        f"## Public thing (2026)\nDoes X. Code: https://github.com/{GITHUB_USER}/public-thing\n\n"
        "## Secret thing (2026)\nDoes Y.\n"
    )
    assert unlinked_projects(markdown) == ["Projects > Secret thing (2026)"]


def test_links_to_other_accounts_do_not_count():
    markdown = "# Projects\n\n## Fork (2026)\nhttps://github.com/someone-else/repo\n"
    assert unlinked_projects(markdown) == ["Projects > Fork (2026)"]
