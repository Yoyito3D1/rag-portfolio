# Set up your own

This guide turns a copy of this repository into an "Ask about me" page on your own GitHub and
Cloudflare accounts. Hosting and model calls stay within the free tiers of both.

You start from a fictional sample profile, so the first deploy has something to answer about, and
then replace it with your own.

## What you need

- A GitHub account and a free Cloudflare account.
- Node.js 24 or later and Python 3.10 or later, for the one-off setup in step 3.

## 1. Create your copy

Open this repository on GitHub, choose **Use this template → Create a new repository**, and make it
public (GitHub Pages on a free plan needs a public repository). Clone it to your machine.

## 2. Find your workers.dev subdomain

In the Cloudflare dashboard, open **Workers & Pages**. Your account subdomain is shown as
`<subdomain>.workers.dev`. If you have never deployed a Worker, Cloudflare asks you to choose one.

## 3. Start from the sample profile

From the root of your copy:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m ingest.start_fresh --github-user <user> --repo <repo> --workers-subdomain <subdomain>
```

The command prints what it is about to change. Run it again with `--yes` to apply it. It:

- replaces `data/profile/` with the sample profile of Alex Example, a fictional developer,
  and `eval/questions.json` with matching questions;
- writes `persona.json` with your page and Worker addresses, and regenerates `docs/index.html` and
  the Worker settings from it;
- replaces `README.md` with a short one for your project.

Then update the generated Worker types:

```bash
cd worker && npm ci && npm run types && cd ..
```

## 4. Create a Cloudflare API token

In Cloudflare, go to **My Profile → API Tokens → Create Token** and start from the **Edit
Cloudflare Workers** template. That template has no access to Workers AI, so add two permissions:
**Account → Workers AI → Read** and **Account → Workers AI → Edit**. Under Account Resources,
select only your account. Copy the token; Cloudflare shows it once.

You also need your **Account ID**, shown in the dashboard under Workers & Pages.

## 5. Add the token to GitHub

In your repository, open **Settings → Secrets and variables → Actions** and add:

| Type | Name | Value |
|---|---|---|
| Secret | `CLOUDFLARE_API_TOKEN` | the token from step 4 |
| Secret | `CLOUDFLARE_ACCOUNT_ID` | your account ID |
| Variable | `DEPLOY_WORKER` | `true` |

## 6. Publish

In **Settings → Pages**, set the source to **Deploy from a branch**, branch `main`, folder `/docs`.

Commit everything and push to `main`. The CI workflow runs the tests, builds the index from the
sample profile, asks the Worker every question in `eval/questions.json`, and deploys only if all of
them pass. When it finishes, your page is live at `https://<user>.github.io/<repo>/`.

## 7. Replace the sample with your profile

1. **Write your profile** in `data/profile/` as Markdown. Delete `profile.md` and split your
   content however you like (`experience.md`, `skills.md`, ...). Give each job, project or topic
   its own heading, because passages are split on headings. Write about yourself in the third
   person, and keep your name out of headings: a name in a heading makes that passage match almost
   every question.
2. **Update `persona.json`**: `name`, `fullName`, `tagline` and the example questions shown under
   the search box. Then run `python -m ingest.persona`, and `npm run types` in `worker/`.
3. **Rewrite `eval/questions.json`** for your profile. Each answerable question names the heading
   the answer should come from (`expect_heading`), and can name a word the answer must contain
   (`expect_text`). The heading is matched as text within the passage's heading path, and
   `"A|B"` accepts either. Short sections are merged under their parent heading, so a top-level
   heading such as `Experience` is the safer choice. Questions it must decline, such as salary or
   home address, use `"expect_heading": null`. The deploy stops if these fail, so they need to
   match your profile.
4. Push. CI re-embeds the profile, runs the evaluation and deploys.

## Before you push your profile

Everything in `data/profile/` is public: it appears on the page and in `worker/src/index.json`.

- `ingest/tests/test_privacy.py` blocks common personal details (email addresses, phone numbers,
  street addresses, postcodes, salary figures). The patterns are tuned for Spain; adjust
  `ingest/privacy.py` for your country. Read your profile once more as a stranger would; no test
  replaces that.
- If you list projects in `data/profile/projects.md`, each one must link to a public repository of
  yours (`ingest/tests/test_public_repos.py`), so a private project never ends up on the page.

## Working locally

With `npx wrangler login` done once, `scripts/build-and-eval.sh` starts the Worker on your
machine, rebuilds the index if the profile changed, and runs the evaluation, the same steps CI
runs before deploying. To preview the page, run `python -m http.server 8000 --directory docs` and
open http://localhost:8000; it talks to the local Worker.

## Troubleshooting

**The deploy stops at "Rebuild index if stale, then run the eval".** Open the job log. A `FAIL`
line names the question that failed. Fix the profile or the question and push again. You can also
re-run the workflow from the Actions tab.

**That step fails with an authentication error.** The API token is missing the Workers AI
permissions from step 4.

**The page says the backend is not reachable.** Check that `workerUrl` in `persona.json` matches
the URL that `wrangler deploy` printed in the Actions log. Fix it, run `python -m ingest.persona`,
and push.

**The page shows "Recorded run" instead of live answers.** It could not reach the Worker (a
network that blocks Cloudflare, or the free daily quota used up) and is replaying the answers
recorded at the last successful deploy. Live answers come back on their own once the Worker is
reachable.

**Questions return "Origin not allowed".** `siteUrl` in `persona.json` does not match the address
of your page.
