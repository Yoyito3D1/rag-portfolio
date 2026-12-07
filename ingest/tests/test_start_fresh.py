"""start_fresh turns a copy of this repository into a clean starting point for someone else."""

import json
from pathlib import Path

import pytest

from ingest import start_fresh as sf

OLD_PERSONA = {
    "name": "Jo",
    "fullName": "Jo Original",
    "tagline": "the original author",
    "githubUser": "jo-o",
    "repo": "ask-jo",
    "siteUrl": "https://jo-o.github.io/ask-jo/",
    "workerUrl": "https://ask-jo.jo.workers.dev",
    "examples": ["Where does Jo work?"],
}
SAMPLE_PERSONA = {
    "name": "Alex",
    "fullName": "Alex Example",
    "tagline": "a fictional web developer",
    "examples": ["Which projects used Svelte?", "What is his salary?"],
}
WRANGLER = (
    '{\n  "name": "ask-jo",\n  "vars": {\n    "ALLOWED_ORIGINS": "https://jo-o.github.io",\n'
    '    "EMBEDDING_MODEL": "@cf/baai/bge-m3",\n    "PERSON_NAME": "Jo"\n  }\n}\n'
)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    files = {
        "persona.json": json.dumps(OLD_PERSONA),
        "README.md": "# Ask about Jo\n",
        "data/profile/README.md": "How to write your profile.",
        "data/profile/about.md": "# About\nJo is the original author.",
        "data/profile/projects.md": "# Projects\n## Secret",
        "data/example/profile.md": "# About\nAlex Example is fictional.",
        "data/example/persona.json": json.dumps(SAMPLE_PERSONA),
        "eval/questions.json": '[{"question": "Where does Jo work?"}]',
        "eval/questions.example.json": '[{"question": "Which projects used Svelte?"}]',
        "worker/wrangler.jsonc": WRANGLER,
        "docs/index.template.html": "<title>Ask about {{name}}</title><a href=\"{{repoUrl}}\">code</a>",
        "docs/index.html": "<title>Ask about Jo</title>",
        "docs/demo.gif": "not really a gif",
        "docs/recorded.json": "{}",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_site_url_for_a_project_repo_and_for_a_user_site():
    assert sf.site_url("Ada-L", "ask-ada") == "https://ada-l.github.io/ask-ada/"
    assert sf.site_url("Ada-L", "ada-l.github.io") == "https://ada-l.github.io/"


def test_worker_name_is_a_valid_workers_dev_name():
    assert sf.worker_name("Ask_Ada.v2") == "ask-ada-v2"


def test_start_fresh_swaps_the_profile_for_the_sample(repo: Path):
    sf.run(repo, github_user="ada-l", repo_name="ask-ada", workers_subdomain="ada")

    assert sorted(p.name for p in (repo / "data" / "profile").iterdir()) == ["README.md", "profile.md"]
    assert (repo / "data" / "profile" / "profile.md").read_text(encoding="utf-8").startswith("# About\nAlex")
    assert "Svelte" in (repo / "eval" / "questions.json").read_text(encoding="utf-8")
    assert not (repo / "docs" / "demo.gif").exists()  # a recording of the old persona's page
    assert not (repo / "docs" / "recorded.json").exists()  # recorded answers about the old persona


def test_start_fresh_writes_the_new_persona_and_regenerates_page_and_config(repo: Path):
    sf.run(repo, github_user="ada-l", repo_name="ask-ada", workers_subdomain="ada")

    persona = json.loads((repo / "persona.json").read_text(encoding="utf-8"))
    assert persona == {
        **SAMPLE_PERSONA,
        "githubUser": "ada-l",
        "repo": "ask-ada",
        "siteUrl": "https://ada-l.github.io/ask-ada/",
        "workerUrl": "https://ask-ada.ada.workers.dev",
    }
    assert (repo / "docs" / "index.html").read_text(encoding="utf-8") == (
        '<title>Ask about Alex</title><a href="https://github.com/ada-l/ask-ada">code</a>'
    )
    wrangler = (repo / "worker" / "wrangler.jsonc").read_text(encoding="utf-8")
    assert '"name": "ask-ada"' in wrangler
    assert '"PERSON_NAME": "Alex"' in wrangler
    assert '"ALLOWED_ORIGINS": "https://ada-l.github.io,http://localhost:8000,http://127.0.0.1:8000"' in wrangler


def test_start_fresh_writes_a_readme_that_credits_the_original(repo: Path):
    sf.run(repo, github_user="ada-l", repo_name="ask-ada", workers_subdomain="ada")

    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Ask about Alex")
    assert "https://ada-l.github.io/ask-ada/" in readme
    assert "[Jo Original](https://github.com/jo-o/ask-jo)" in readme
    assert "Jo is the original author" not in readme


def test_dry_run_changes_nothing(repo: Path):
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    plan = sf.run(repo, github_user="ada-l", repo_name="ask-ada", workers_subdomain="ada", dry_run=True)
    assert plan and all(isinstance(step, str) for step in plan)
    assert {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()} == before
