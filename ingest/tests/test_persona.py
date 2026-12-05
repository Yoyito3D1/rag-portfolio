"""persona.json is the one place that says whose RAG this is.

Fitness functions at the bottom: the generated page and Worker config must match persona.json, and
no code file may hard-code the persona (so the repo works as a template for anyone).
"""

import re
from pathlib import Path

import pytest

from ingest import persona as p

ROOT = Path(__file__).resolve().parents[2]

ADA = {
    "name": "Ada",
    "fullName": "Ada Lovelace",
    "tagline": "an analyst who writes programs for engines that don't exist yet",
    "githubUser": "ada-l",
    "repo": "ask-ada",
    "siteUrl": "https://ada-l.github.io/ask-ada/",
    "workerUrl": "https://ask-ada.ada.workers.dev",
    "examples": ["What did Ada build?", "Què va estudiar?"],
}


def test_render_fills_every_placeholder():
    template = "{{name}}|{{fullName}}|{{tagline}}|{{siteUrl}}|{{repoUrl}}|{{githubUrl}}|{{workerUrl}}|{{firstExample}}|{{exampleButtons}}"
    out = p.render_page(template, ADA)
    assert "{{" not in out
    assert out.startswith("Ada|Ada Lovelace|an analyst")
    assert "https://github.com/ada-l/ask-ada|https://github.com/ada-l|https://ask-ada.ada.workers.dev" in out
    assert '<button type="button">What did Ada build?</button>' in out
    assert '<button type="button">Què va estudiar?</button>' in out


def test_render_escapes_html():
    out = p.render_page("{{name}} {{exampleButtons}}", {**ADA, "name": "<b>Ada</b>", "examples": ['"x" & y']})
    assert "&lt;b&gt;Ada&lt;/b&gt;" in out
    assert "&quot;x&quot; &amp; y" in out


def test_unknown_placeholder_is_an_error():
    with pytest.raises(KeyError, match="nickname"):
        p.render_page("{{nickname}}", ADA)


def test_missing_field_is_an_error():
    incomplete = {k: v for k, v in ADA.items() if k != "workerUrl"}
    with pytest.raises(ValueError, match="workerUrl"):
        p.validate(incomplete)


def test_allowed_origins_are_the_site_plus_local_preview():
    assert p.allowed_origins(ADA) == "https://ada-l.github.io,http://localhost:8000,http://127.0.0.1:8000"


def test_update_wrangler_sets_the_persona_vars_and_keeps_the_rest():
    config = '{\n  "vars": {\n    "ALLOWED_ORIGINS": "https://old.example",\n    "EMBEDDING_MODEL": "@cf/baai/bge-m3",\n    "PERSON_NAME": "Old"\n  }\n}'
    out = p.update_wrangler(config, ADA)
    assert '"PERSON_NAME": "Ada"' in out
    assert '"ALLOWED_ORIGINS": "https://ada-l.github.io,http://localhost:8000,http://127.0.0.1:8000"' in out
    assert '"EMBEDDING_MODEL": "@cf/baai/bge-m3"' in out


# --- fitness functions -------------------------------------------------------------------------


def test_generated_page_and_worker_config_match_persona_json():
    persona = p.load()
    page = p.render_page((ROOT / "docs" / "index.template.html").read_text(encoding="utf-8"), persona)
    assert page == (ROOT / "docs" / "index.html").read_text(encoding="utf-8"), "run: python -m ingest.persona"
    wrangler = (ROOT / "worker" / "wrangler.jsonc").read_text(encoding="utf-8")
    assert p.update_wrangler(wrangler, persona) == wrangler, "run: python -m ingest.persona"


CODE = [
    "docs/app.js",
    "docs/index.template.html",
    *[str(f.relative_to(ROOT)) for f in (ROOT / "worker" / "src").glob("*.ts")],
    *[str(f.relative_to(ROOT)) for f in (ROOT / "ingest").glob("*.py")],
    *[str(f.relative_to(ROOT)) for f in (ROOT / "scripts").glob("*")],
]


@pytest.mark.parametrize("path", CODE)
def test_code_does_not_hard_code_the_persona(path: str):
    persona = p.load()
    text = (ROOT / path).read_text(encoding="utf-8")
    for value in (persona["name"], persona["githubUser"], persona["workerUrl"], persona["siteUrl"]):
        assert not re.search(rf"\b{re.escape(value)}\b", text), f"{path} hard-codes {value!r}: read it from persona.json"
