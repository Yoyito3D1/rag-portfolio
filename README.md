# Ask about Jon: a RAG built from scratch

[![CI](https://github.com/Yoyito3D1/rag-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/Yoyito3D1/rag-portfolio/actions/workflows/ci.yml)

Ask a question about my experience and projects, and the page shows **every step** a
Retrieval-Augmented Generation system takes to answer it: the question's embedding, the passages it
retrieves (on a 2-D map of everything it knows), the exact prompt, and the cited answer.

**Live demo:** https://yoyito3d1.github.io/rag-portfolio/

<p align="center">
  <a href="https://yoyito3d1.github.io/rag-portfolio/">
    <img src="docs/demo.png" width="460" alt="The demo answering 'What projects has Jon built?': a cited answer, the question's embedding, and a 2-D map of the retrieved passages">
  </a>
</p>

No LangChain, no vector database, no paid APIs: chunking, cosine similarity, ranking and prompt
building are written by hand, and everything runs on free tiers.

## How it works

```
 ONCE, AHEAD OF TIME (Python)                    ON EVERY QUESTION (Cloudflare Worker)
 ────────────────────────────                    ─────────────────────────────────────
 data/profile/*.md                               question
   │ split on headings, then paragraphs            │ embed (bge-m3, same model)
   ▼                                               ▼
 ~20 passages                                    1024-d query vector
   │ embed each one (bge-m3)                       │ cosine similarity vs every passage
   ▼                                               ▼
 1024-d vectors ── PCA ──▶ 2-D map               top 4 passages
   │                                               │ paste into a grounded prompt
   ▼                                               ▼
 worker/src/index.json ─────────────────────────▶ LLM (Gemma) ──▶ cited answer + full trace
```

| Step | Where | What it does |
|---|---|---|
| Chunking | [`ingest/chunking.py`](ingest/chunking.py) | Splits Markdown on headings so a passage never mixes two jobs; long sections fall back to paragraphs, then sentences. The heading path is embedded with the text. |
| Embedding | [`ingest/build_index.py`](ingest/build_index.py) | Gets a vector per passage from `@cf/baai/bge-m3` (multilingual: Catalan, Spanish, English), normalises them, and runs PCA (via SVD) for the map. |
| Retrieval | [`worker/src/rag.ts`](worker/src/rag.ts) | Cosine similarity against every passage, keep the top 4. Brute force is the right call for a few dozen passages. |
| Generation | [`worker/src/rag.ts`](worker/src/rag.ts), [`index.ts`](worker/src/index.ts) | Builds a prompt that only allows the numbered passages, asks for citations, and requires "I don't have that information" otherwise. |
| Explainer | [`docs/`](docs/) | Plain HTML/CSS/JS on GitHub Pages (served from `/docs`) that draws the trace the Worker returns. |

### Design decisions

- **One JSON file instead of a vector database.** The whole index is a few hundred KB, bundled into
  the Worker. Searching it takes well under a millisecond.
- **Same model at ingest and query time.** The Python script gets its embeddings from the local
  Worker (`wrangler dev`), so the vectors are guaranteed to be comparable.
- **Grounding over fluency.** A portfolio assistant that invents a job is worse than one that says
  "I don't know". The prompt forbids it, and the eval checks it.
- **€0 to run.** GitHub Pages + the Cloudflare Workers free plan (10,000 AI "neurons"/day; one
  question costs ~5). On the free plan, hitting the limit just returns an error, never a bill.
- **Abuse protection.** 5 questions/minute per IP, CORS limited to the site, 300-character questions,
  and the question is treated as untrusted input in the prompt.

## Tests and evaluation

```bash
cd worker && npm test     # Vitest: cosine, top-k, projection, prompt + the HTTP boundary
python -m pytest ingest   # pytest: chunking, normalisation, PCA + the privacy and public-repo checks

# end-to-end eval against the running Worker (spends a few free neurons)
python -m eval.run_eval --questions eval/questions.json
```

Some tests are *fitness functions*: they guard the rules this public demo depends on, so breaking a
rule breaks the build.

| Rule | Test |
|---|---|
| Nothing private in the published profile (email, phone, address, postcode, salary) | [`ingest/tests/test_privacy.py`](ingest/tests/test_privacy.py) |
| Only projects with public code are published (allow-list: each one links a repo that opens without logging in) | [`ingest/tests/test_public_repos.py`](ingest/tests/test_public_repos.py) |
| `/api/embed` doesn't exist in production; rate limit, CORS allowlist and length cap hold *before* any AI call; errors stay generic | [`worker/test/boundary.test.ts`](worker/test/boundary.test.ts) (Workers AI and the rate limiter are faked) |
| Committed `Env` types match `wrangler.jsonc` | CI runs `npm run types` and fails on a diff |
| Answers are grounded | [`eval/run_eval.py`](eval/run_eval.py) |

The eval asks a fixed list of questions in English, Catalan and Spanish. Answerable ones must
retrieve the right passage, cite it, not be a refusal, and (where set) mention a known fact.
Unanswerable ones (salary, phone number) must not cite anything, and prompt-injection attempts must
be rejected. Current result: 12/12 answered, 3/3 refused, 1/1 injection rejected.

### Continuous integration and deployment

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs both test suites, the type check and the
generated-types check on every push and pull request. The eval is not in CI on purpose: it needs
real model calls, which would spend the demo's free daily quota.

Deploying the Worker from CI is opt-in:

1. In Cloudflare, create an API token with the **Edit Cloudflare Workers** template.
2. In the GitHub repo → Settings → Secrets and variables → Actions, add the secrets
   `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, and the variable `DEPLOY_WORKER=true`.
3. Every push to `main` that passes the tests then runs `wrangler deploy`.

GitHub Pages redeploys `docs/` on its own.

## Run it yourself

Requirements: Node 24+, Python 3.10+, a free Cloudflare account.

```bash
# 1. Worker (terminal 1)
cd worker
npm install
echo DEV_MODE=true > .dev.vars                 # enables /api/embed locally, skips rate limit
npx wrangler login
npm run dev                                    # http://127.0.0.1:8787

# 2. Index your documents (terminal 2)
python -m venv .venv && .venv/Scripts/activate # or: source .venv/bin/activate
pip install -r requirements.txt
python -m ingest.build_index                   # data/profile/*.md -> worker/src/index.json

# 3. Explainer page
python -m http.server 8000 --directory docs    # http://localhost:8000

# 4. Deploy
cd worker && npm run deploy                    # then set API in docs/app.js to your workers.dev URL
```

Try it with the fictional sample profile: `python -m ingest.build_index --data data/example`.

## Stack

Python · NumPy · TypeScript · Cloudflare Workers + Workers AI (`bge-m3`, `gemma-4-26b-a4b-it`) ·
Vitest · pytest · GitHub Actions · GitHub Pages

## About me

I'm **Jon Jordi Salvadó**, a junior developer in Tarragona (Spain) building automation, AI agents and
data pipelines, and looking for AI engineer, automation or full-stack roles. Ask the
[demo](https://yoyito3d1.github.io/rag-portfolio/) anything about my experience, or reach me through
[GitHub](https://github.com/Yoyito3D1).

## License

[MIT](LICENSE)
