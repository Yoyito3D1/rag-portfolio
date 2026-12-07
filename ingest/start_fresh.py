"""Turn a copy of this repository into a clean starting point for a new owner.

Replaces the current profile with the fictional sample in data/example/, points persona.json and
the Worker config at the new owner's GitHub and Cloudflare accounts, and writes a short README
that credits the original. The sample gives a working site on the first deploy; the owner then
replaces it with their own Markdown. See SETUP.md.

Usage:  python -m ingest.start_fresh --github-user USER --repo REPO --workers-subdomain SUBDOMAIN
        (prints the plan; add --yes to apply it)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from ingest import persona as persona_config

ROOT = persona_config.ROOT

README = """# Ask about {name}

A question-answering page about {fullName}, built on a retrieval-augmented generation (RAG)
pipeline written from scratch.

**Live page:** {siteUrl}

Visitors ask a question and the page shows each step behind the answer: the question's embedding,
the passages retrieved from the profile, the prompt sent to the model, and the cited answer.

## Updating the profile

The content lives in `data/profile/` as Markdown, and the evaluation questions in
`eval/questions.json`. Push changes to `main`: CI rebuilds the index, runs the evaluation and
deploys the Worker only if every check passes. [SETUP.md](SETUP.md) covers the first-time setup and
running everything locally.

## Credits

Based on the template by [{originalAuthor}]({originalRepo}). Released under the MIT License.
"""


def site_url(github_user: str, repo_name: str) -> str:
    user = github_user.lower()
    if repo_name.lower() == f"{user}.github.io":
        return f"https://{user}.github.io/"
    return f"https://{user}.github.io/{repo_name}/"


def worker_name(repo_name: str) -> str:
    """workers.dev names allow lowercase letters, digits and dashes."""
    return re.sub(r"[^a-z0-9]+", "-", repo_name.lower()).strip("-")


def run(root: Path, github_user: str, repo_name: str, workers_subdomain: str, dry_run: bool = False) -> list[str]:
    """Apply (or, with dry_run, only describe) every step. Returns the steps as sentences."""
    profile_dir, example_dir = root / "data" / "profile", root / "data" / "example"
    old = persona_config.load(root / "persona.json")
    worker = worker_name(repo_name)
    new = {
        **json.loads((example_dir / "persona.json").read_text(encoding="utf-8")),
        "githubUser": github_user,
        "repo": repo_name,
        "siteUrl": site_url(github_user, repo_name),
        "workerUrl": f"https://{worker}.{workers_subdomain}.workers.dev",
    }
    old_files = sorted(p for p in profile_dir.glob("*.md") if p.name != "README.md")

    steps = [
        f"Remove the current profile: {', '.join(p.name for p in old_files) or 'nothing to remove'}",
        "Copy the sample profile to data/profile/profile.md and the sample questions to eval/questions.json",
        f"Write persona.json for {new['fullName']} ({new['siteUrl']}, {new['workerUrl']})",
        f"Rename the Worker to {worker!r} and regenerate docs/index.html and the Worker config",
        f"Write a new README.md that credits {old['fullName']}, and remove docs/demo.gif and docs/recorded.json",
    ]
    if dry_run:
        return steps

    for path in old_files:
        path.unlink()
    shutil.copyfile(example_dir / "profile.md", profile_dir / "profile.md")
    shutil.copyfile(root / "eval" / "questions.example.json", root / "eval" / "questions.json")

    (root / "persona.json").write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    wrangler = root / "worker" / "wrangler.jsonc"
    config, count = re.subn(r'^(\s*"name"\s*:\s*)"[^"]*"', rf'\g<1>"{worker}"', wrangler.read_text(encoding="utf-8"), count=1, flags=re.M)
    if count != 1:
        raise ValueError("No top-level \"name\" in worker/wrangler.jsonc")
    wrangler.write_text(config, encoding="utf-8", newline="\n")
    persona_config.apply(root)

    readme = README.format(
        **new, originalAuthor=old["fullName"], originalRepo=f"https://github.com/{old['githubUser']}/{old['repo']}"
    )
    (root / "README.md").write_text(readme, encoding="utf-8", newline="\n")
    (root / "docs" / "demo.gif").unlink(missing_ok=True)
    (root / "docs" / "recorded.json").unlink(missing_ok=True)  # answers about the old persona
    return steps


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--github-user", required=True, help="your GitHub username")
    parser.add_argument("--repo", required=True, help="the name of your copy of this repository")
    parser.add_argument("--workers-subdomain", required=True, help="the X in X.workers.dev (Cloudflare → Workers & Pages)")
    parser.add_argument("--yes", action="store_true", help="apply the changes (without it, only print the plan)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # names with accents on a Windows console

    steps = run(ROOT, args.github_user, args.repo, args.workers_subdomain, dry_run=not args.yes)
    print("\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1)))
    if not args.yes:
        print("\nNothing changed yet. Run again with --yes to apply.")
        return
    print("\nDone. Next: `npm run types` in worker/, review the changes, commit and push (see SETUP.md).")


if __name__ == "__main__":
    main()
