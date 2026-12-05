"""persona.json -> the explainer page and the Worker config.

Everything that says *whose* RAG this is lives in persona.json. This script writes it into:
  - docs/index.html     rendered from docs/index.template.html ({{name}}, {{exampleButtons}}, ...)
  - worker/wrangler.jsonc  PERSON_NAME and ALLOWED_ORIGINS

Both outputs are committed (GitHub Pages and wrangler read them as they are, no build step), and
ingest/tests/test_persona.py fails if they drift from persona.json.

Usage:  python -m ingest.persona     then, in worker/:  npm run types
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PERSONA_FILE = ROOT / "persona.json"
TEMPLATE = ROOT / "docs" / "index.template.html"
PAGE = ROOT / "docs" / "index.html"
WRANGLER_CONFIG = ROOT / "worker" / "wrangler.jsonc"

REQUIRED = ("name", "fullName", "tagline", "githubUser", "repo", "siteUrl", "workerUrl", "examples")
LOCAL_ORIGINS = ("http://localhost:8000", "http://127.0.0.1:8000")  # `python -m http.server 8000 --directory docs`
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def validate(persona: dict) -> dict:
    missing = [key for key in REQUIRED if not persona.get(key)]
    if missing:
        raise ValueError(f"persona.json is missing: {', '.join(missing)}")
    return persona


def load(path: Path = PERSONA_FILE) -> dict:
    return validate(json.loads(path.read_text(encoding="utf-8")))


def _values(persona: dict) -> dict[str, str]:
    escape = lambda s: html.escape(s, quote=True)  # noqa: E731
    buttons = "\n      ".join(f'<button type="button">{escape(q)}</button>' for q in persona["examples"])
    plain = {
        "name": persona["name"],
        "fullName": persona["fullName"],
        "tagline": persona["tagline"],
        "siteUrl": persona["siteUrl"],
        "repoUrl": f"https://github.com/{persona['githubUser']}/{persona['repo']}",
        "githubUrl": f"https://github.com/{persona['githubUser']}",
        "workerUrl": persona["workerUrl"],
        "firstExample": persona["examples"][0],
    }
    return {**{k: escape(v) for k, v in plain.items()}, "exampleButtons": buttons}


def render_page(template: str, persona: dict) -> str:
    values = _values(persona)

    def fill(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"Unknown placeholder {{{{{key}}}}}; known: {', '.join(values)}")
        return values[key]

    return PLACEHOLDER.sub(fill, template)


def allowed_origins(persona: dict) -> str:
    site = urlsplit(persona["siteUrl"])
    return ",".join([f"{site.scheme}://{site.netloc}", *LOCAL_ORIGINS])


def update_wrangler(config: str, persona: dict) -> str:
    """Set the two persona vars in wrangler.jsonc, leaving every other line untouched."""
    for key, value in (("PERSON_NAME", persona["name"]), ("ALLOWED_ORIGINS", allowed_origins(persona))):
        config, count = re.subn(rf'("{key}"\s*:\s*)"[^"]*"', lambda m: f'{m.group(1)}{json.dumps(value, ensure_ascii=False)}', config)
        if count != 1:
            raise ValueError(f"Expected exactly one {key} in wrangler.jsonc, found {count}")
    return config


def apply(root: Path = ROOT) -> dict:
    """Write persona.json (in `root`) into the page and the Worker config. Returns the persona."""
    persona = load(root / PERSONA_FILE.relative_to(ROOT))
    page, template, wrangler = (root / f.relative_to(ROOT) for f in (PAGE, TEMPLATE, WRANGLER_CONFIG))
    page.write_text(render_page(template.read_text(encoding="utf-8"), persona), encoding="utf-8", newline="\n")
    wrangler.write_text(update_wrangler(wrangler.read_text(encoding="utf-8"), persona), encoding="utf-8", newline="\n")
    return persona


def main() -> None:
    persona = apply()
    print(f"Wrote {PAGE.relative_to(ROOT)} and {WRANGLER_CONFIG.relative_to(ROOT)} for {persona['name']}.")
    print("Now run `npm run types` in worker/ so the generated Env types match.")


if __name__ == "__main__":
    main()
