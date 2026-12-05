"""Build worker/src/index.json from the Markdown files in data/profile/.

    1. read every .md file          -> documents
    2. chunk them (chunking.py)     -> ~20 small passages
    3. embed each passage (bge-m3)  -> one 1024-number vector per passage
    4. PCA down to 2-D              -> coordinates for the map on the explainer page
    5. write index.json             -> bundled into the Cloudflare Worker

Embeddings come from the local `wrangler dev` server (DEV_MODE=true in worker/.dev.vars),
so ingest and live queries are guaranteed to use the exact same model.

Usage:  python -m ingest.build_index [--data data/profile] [--embed-url http://127.0.0.1:8787/api/embed]
        python -m ingest.build_index --check      # exit 1 if index.json is out of step with the Markdown
        python -m ingest.build_index --if-stale   # rebuild only when it is (saves free AI quota)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ingest.chunking import Chunk, chunk_document

ROOT = Path(__file__).resolve().parent.parent
WRANGLER_CONFIG = ROOT / "worker" / "wrangler.jsonc"
BATCH_SIZE = 50
DECIMALS = 5  # keeps index.json small; similarity scores don't change at this precision


def load_chunks(data_dir: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(data_dir.glob("*.md")):
        if path.name.startswith("_") or path.name == "README.md":
            continue  # _drafts.md and this folder's README are not part of the corpus
        chunks.extend(chunk_document(path.name, path.read_text(encoding="utf-8")))
    return chunks


def embed(texts: list[str], url: str) -> tuple[str, np.ndarray]:
    vectors: list[list[float]] = []
    model = ""
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        request = urllib.request.Request(
            url, data=json.dumps({"texts": batch}).encode(), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.load(response)
        model = payload["model"]
        vectors.extend(payload["vectors"])
    return model, np.array(vectors, dtype=np.float64)


def normalise(vectors: np.ndarray) -> np.ndarray:
    """Scale every vector to length 1, so cosine similarity is just a dot product."""
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(lengths == 0, 1, lengths)


def pca_2d(vectors: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Principal component analysis via SVD: the two directions along which the chunks differ most."""
    mean = vectors.mean(axis=0)
    centered = vectors - mean
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    components = np.zeros((2, vectors.shape[1]))
    components[: min(2, len(vt))] = vt[:2]
    return mean, components, centered @ components.T


def build_index(chunks: list[Chunk], model: str, vectors: np.ndarray) -> dict:
    vectors = normalise(vectors)
    mean, components, xy = pca_2d(vectors)
    r = lambda array: np.round(array, DECIMALS).tolist()  # noqa: E731
    return {
        "embeddingModel": model,
        "dimensions": int(vectors.shape[1]),
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chunks": [
            {"id": c.id, "source": c.source, "heading": c.heading, "text": c.text, "embedding": r(v), "xy": r(p)}
            for c, v, p in zip(chunks, vectors, xy)
        ],
        "projection": {"mean": r(mean), "components": r(components)},
    }


def configured_model(config: Path = WRANGLER_CONFIG) -> str:
    """The EMBEDDING_MODEL the Worker uses at query time, read from wrangler.jsonc."""
    match = re.search(r'"EMBEDDING_MODEL"\s*:\s*"([^"]+)"', config.read_text(encoding="utf-8"))
    if not match:
        raise ValueError(f"No EMBEDDING_MODEL in {config}")
    return match.group(1)


def stale_reasons(chunks: list[Chunk], index: dict, model: str) -> list[str]:
    """Why index.json no longer matches the Markdown and the configured model ([] = up to date).

    Only the passages and the model are compared, never the vectors, so this costs no AI quota.
    """
    reasons: list[str] = []
    if index.get("embeddingModel") != model:
        reasons.append(f"embedding model {index.get('embeddingModel')}, wrangler.jsonc says {model}")
    wanted = {c.id: (c.source, c.heading, c.text) for c in chunks}
    have = {c["id"]: (c["source"], c["heading"], c["text"]) for c in index.get("chunks", [])}
    changed = sorted(i for i in wanted.keys() | have.keys() if wanted.get(i) != have.get(i))
    if changed:
        reasons.append("passages changed: " + ", ".join(changed))
    return reasons


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "profile")
    parser.add_argument("--embed-url", default="http://127.0.0.1:8787/api/embed")
    parser.add_argument("--out", type=Path, default=ROOT / "worker" / "src" / "index.json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="only report whether the index is stale (exit 1 if so)")
    mode.add_argument("--if-stale", action="store_true", help="rebuild only if the index is stale")
    args = parser.parse_args()

    chunks = load_chunks(args.data)
    if not chunks:
        sys.exit(f"No Markdown found in {args.data}")
    print(f"{len(chunks)} chunks from {args.data}")

    if args.check or args.if_stale:
        current = json.loads(args.out.read_text(encoding="utf-8")) if args.out.exists() else {}
        reasons = stale_reasons(chunks, current, configured_model())
        print("Index is stale: " + "; ".join(reasons) if reasons else "Index is up to date.")
        if args.check:
            sys.exit(1 if reasons else 0)
        if not reasons:
            return

    model, vectors = embed([c.text_for_embedding for c in chunks], args.embed_url)
    print(f"Embedded with {model}: {vectors.shape[1]} dimensions")

    index = build_index(chunks, model, vectors)
    args.out.write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {args.out} ({args.out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
