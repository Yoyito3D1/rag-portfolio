# rag-portfolio

Public portfolio project: a from-scratch RAG that answers questions about Jon, plus an explainer page.

- `ingest/` (Python): Markdown -> chunks -> bge-m3 embeddings (via local `wrangler dev` /api/embed) -> PCA -> `worker/src/index.json`.
- `worker/` (TypeScript, Cloudflare Worker): `/api/index` (corpus without vectors), `/api/ask` (full trace). Pure logic lives in `src/rag.ts`.
- `docs/` (plain HTML/CSS/JS, GitHub Pages from /docs): renders the trace. No framework, no build step.
- `SETUP.md` + `python -m ingest.start_fresh`: how someone else turns a copy into their own page (sample profile in `data/example/`). Keep code persona-neutral; test fixtures use the fictional Alex.
- `docs/recorded.json`: real answers to the persona's example questions, written by `python -m ingest.recording` after the eval passes; the page replays them when the Worker is unreachable. Never edit it by hand.
- `eval/`: end-to-end questions; answerable ones must be retrieved AND cited (and, if tagged with `language`, not drift between Spanish and Catalan), unanswerable ones must not cite.

Rules
- No LangChain / vector DB: "from scratch" is the point of the project.
- Test first: Vitest for `worker/src/rag.ts`, pytest for `ingest/`. Run `npm test`, `npm run check`, `python -m pytest ingest`.
- Same embedding model at ingest and query time; rebuild the index after changing it or `data/profile/` (`scripts/build-and-eval.sh` rebuilds only if stale, then runs the eval; the optional CI deploy job runs it as a gate). This repo keeps that job off: deploy by hand, `npx wrangler deploy` in `worker/` only after the script passed, and commit `index.json` + `docs/recorded.json` if they changed.
- `data/profile/` is published: no phone, address, salary or client-confidential info.
- Only projects with public code go in `data/profile/`: every project links its public repo (`test_public_repos.py`). Never name or describe private repos anywhere in this repo.
- Must stay on free tiers. Keep the rate limit, CORS allowlist and question length cap.
- Persona values (name, URLs, GitHub user, example questions) live only in `persona.json`. Edit `docs/index.template.html`, never `docs/index.html`; then run `python -m ingest.persona` (`test_persona.py` fails on drift or on a hard-coded persona).
- After changing `wrangler.jsonc`, run `npm run types` (never hand-write `Env`; CI fails if the committed types are stale).
