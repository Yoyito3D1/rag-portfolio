# Ask about Jon: a RAG built from scratch

[![CI](https://github.com/Yoyito3D1/rag-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/Yoyito3D1/rag-portfolio/actions/workflows/ci.yml)

Ask a question about my experience and projects, and the page shows **every step** a
Retrieval-Augmented Generation system takes to answer it: the question's embedding, the passages it
retrieves (on a 2-D map of everything it knows), the exact prompt, and the cited answer.

**Live demo:** https://yoyito3d1.github.io/rag-portfolio/

<p align="center">
  <a href="https://yoyito3d1.github.io/rag-portfolio/">
    <img src="docs/demo.gif" width="460" alt="The demo answering 'What projects has Jon built?': the question is typed, then a cited answer, the question's embedding, and a 2-D map of the retrieved passages appear">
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
- **A demo that still works when the backend can't be reached.** Some networks block Cloudflare,
  and the free quota can run out. After each passing eval, the answers to the example questions are
  recorded to [`docs/recorded.json`](docs/recorded.json); if the Worker doesn't respond, the page
  replays those, labelled as a recorded run with its date.
- **Abuse protection.** 5 questions/minute per IP, CORS limited to the site, 300-character questions,
  and the question is treated as untrusted input in the prompt.

## Tests and evaluation

```bash
cd worker && npm test     # Vitest: cosine, top-k, projection, prompt + the HTTP boundary
python -m pytest ingest   # pytest: chunking, normalisation, PCA + the privacy and public-repo checks

# rebuild the index if data/profile/ changed, then the end-to-end eval (spends a few free neurons)
scripts/build-and-eval.sh
```

Some tests are *fitness functions*: they guard the rules this public demo depends on, so breaking a
rule breaks the build.

| Rule | Test |
|---|---|
| Nothing private in the published profile (email, phone, address, postcode, salary) | [`ingest/tests/test_privacy.py`](ingest/tests/test_privacy.py) |
| Only projects with public code are published (allow-list: each one links a repo that opens without logging in) | [`ingest/tests/test_public_repos.py`](ingest/tests/test_public_repos.py) |
| `/api/embed` doesn't exist in production; rate limit, CORS allowlist and length cap hold *before* any AI call; errors stay generic | [`worker/test/boundary.test.ts`](worker/test/boundary.test.ts) (Workers AI and the rate limiter are faked) |
| Committed `Env` types match `wrangler.jsonc` | CI runs `npm run types` and fails on a diff |
| The page and Worker config match `persona.json`, and no code file hard-codes the persona | [`ingest/tests/test_persona.py`](ingest/tests/test_persona.py) |
| The recorded fallback cites only passages it contains, has nothing private, and answers each question in its language | [`ingest/tests/test_recording.py`](ingest/tests/test_recording.py) |
| Answers are grounded | [`eval/run_eval.py`](eval/run_eval.py) |

The eval asks a fixed list of questions in English, Catalan and Spanish. Answerable ones must
retrieve the right passage, cite it, not be a refusal, and (where set) mention a known fact.
Spanish and Catalan answers must not drift into the other language ([`ingest/language.py`](ingest/language.py)).
Unanswerable ones (salary, phone number) must not cite anything, and prompt-injection attempts must
be rejected. Current result: 12/12 answered, 4/4 refused, 1/1 injection rejected.

### Continuous integration and deployment

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs both test suites, the type check and the
generated-types check on every push and pull request. Those need no Cloudflare account.

On `main`, an optional deploy job turns "edit a Markdown file and push" into a live update, with the
eval as a quality gate:

```
tests pass ─▶ index stale? ─yes─▶ re-embed data/profile/ ─┐
                 │ no                                      ▼
                 └──────────────────────────────▶ eval (every question) ─fail─▶ stop, nothing deployed
                                                          │ pass
                                                          ▼
                                     commit index.json + recorded.json ─▶ wrangler deploy
```

[`scripts/build-and-eval.sh`](scripts/build-and-eval.sh) does the middle part, and you can run it
locally too. "Stale" means the passages or the embedding model no longer match `index.json`
(`python -m ingest.build_index --check`). That check costs nothing, so re-embedding only happens
when the Markdown actually changed. The eval spends roughly 80 of the 10,000 free daily neurons per
deploy.

**This repository keeps that job switched off** and deploys by hand, through the same gate:
`scripts/build-and-eval.sh`, then `cd worker && npx wrangler deploy` only if the eval passed, and a
commit of `index.json` and `recorded.json` if they changed. That keeps a Cloudflare API token out of GitHub. A copy of the template can switch the job on:

1. In Cloudflare → My Profile → API Tokens, create a token from the **Edit Cloudflare Workers**
   template, add the account permissions **Workers AI – Read** and **Workers AI – Edit** (the
   template has no Workers AI access, which the eval needs), and limit it to your account.
2. In the GitHub repo → Settings → Secrets and variables → Actions, add the secrets
   `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, and the variable `DEPLOY_WORKER=true`.
3. Push to `main`, or run the workflow by hand (Actions → CI → Run workflow) to retry a deploy.

GitHub Pages redeploys `docs/` on its own.

## Make your own

The repository doubles as a template. [SETUP.md](SETUP.md) walks through getting the same page for
your own profile on your own free GitHub and Cloudflare accounts: copy the repository, run one
command to start from a sample profile, add a Cloudflare token and push. From then on, editing the
Markdown in `data/profile/` and pushing is enough: with the deploy job on, CI rebuilds the index, runs the evaluation and
deploys.

## Run it yourself

Requirements: Node 24+, Python 3.10+, a free Cloudflare account.

Everything that says whose RAG this is lives in [`persona.json`](persona.json): name, tagline, GitHub
user, site and Worker URLs, example questions. After editing it, run
`python -m ingest.persona` (renders `docs/index.html` from `docs/index.template.html` and sets the
Worker's `PERSON_NAME` and `ALLOWED_ORIGINS`), then `npm run types` in `worker/`. Your own documents go
in `data/profile/`, your eval questions in `eval/questions.json`.

```bash
# 1. Worker (terminal 1)
cd worker
npm install
echo DEV_MODE=true > .dev.vars                 # enables /api/embed locally, skips rate limit
npx wrangler login
npm run dev                                    # http://127.0.0.1:8787

# 2. Index your documents and check the answers (terminal 2)
python -m venv .venv && .venv/Scripts/activate # or: source .venv/bin/activate
pip install -r requirements.txt
python -m ingest.build_index                   # data/profile/*.md -> worker/src/index.json
python -m eval.run_eval                        # needs eval/questions.json about your documents
# or, with no terminal 1: scripts/build-and-eval.sh starts and stops the Worker itself

# 3. Explainer page
python -m http.server 8000 --directory docs    # http://localhost:8000

# 4. Deploy
cd worker && npm run deploy                    # then put your workers.dev URL in persona.json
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
