"""Record real answers to the example questions into docs/recorded.json.

When the Worker can't be reached (a network that blocks Cloudflare, the free daily quota used up),
the page falls back to this file, served by GitHub Pages next to it, and shows a recorded run
instead of an error. It holds the public corpus (no vectors) and one full trace per example
question from persona.json.

Usage:  python -m ingest.recording [--api http://127.0.0.1:8787] [--if-stale]
        (scripts/build-and-eval.sh runs it with --if-stale after the eval passes)
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from eval.run_eval import ask
from ingest.persona import load as load_persona
from ingest.privacy import find_private_data

ROOT = Path(__file__).resolve().parent.parent
RECORDED = ROOT / "docs" / "recorded.json"
INDEX = ROOT / "worker" / "src" / "index.json"


def build(corpus: dict, traces: dict[str, dict], recorded_at: str) -> dict:
    return {"recordedAt": recorded_at, "corpus": corpus, "traces": traces}


def is_stale(recording: dict | None, index_created_at: str, examples: list[str]) -> bool:
    """Re-record when the index was rebuilt or the example questions changed."""
    if not recording:
        return True
    return recording["corpus"].get("createdAt") != index_created_at or list(recording["traces"]) != examples


def problems(recording: dict) -> list[str]:
    """Anything that would make the recording wrong or unsafe to publish ([] = fine)."""
    ids = {chunk["id"] for chunk in recording["corpus"]["chunks"]}
    found: list[str] = []
    for question, trace in recording["traces"].items():
        for hit in trace["retrieval"]["hits"]:
            if hit["id"] not in ids:
                found.append(f"{question}: cites {hit['id']}, which is not in the recorded corpus")
        found.extend(f"{question}: answer contains {item}" for item in find_private_data(trace["generation"]["answer"]))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://127.0.0.1:8787")
    parser.add_argument("--if-stale", action="store_true", help="only record if the index or the examples changed")
    args = parser.parse_args()

    examples = load_persona()["examples"]
    index_created_at = json.loads(INDEX.read_text(encoding="utf-8"))["createdAt"]
    current = json.loads(RECORDED.read_text(encoding="utf-8")) if RECORDED.exists() else None
    if args.if_stale and not is_stale(current, index_created_at, examples):
        print("Recording is up to date.")
        return

    with urllib.request.urlopen(f"{args.api}/api/index", timeout=30) as response:
        corpus = json.load(response)
    if corpus["createdAt"] != index_created_at:
        raise SystemExit("The Worker serves a different index than worker/src/index.json; restart it and retry.")
    traces = {question: ask(args.api, question) for question in examples}
    recording = build(corpus, traces, datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if issues := problems(recording):
        raise SystemExit("Not saving the recording:\n" + "\n".join(issues))
    RECORDED.write_text(json.dumps(recording, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"Recorded {len(traces)} answers to {RECORDED.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
