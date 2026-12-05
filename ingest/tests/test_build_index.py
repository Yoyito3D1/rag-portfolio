import numpy as np

from ingest.build_index import build_index, configured_model, normalise, pca_2d, stale_reasons
from ingest.chunking import Chunk


def test_normalise_gives_unit_vectors_and_leaves_zero_vectors_alone():
    out = normalise(np.array([[3.0, 4.0], [0.0, 0.0]]))
    assert np.allclose(out[0], [0.6, 0.8])
    assert np.allclose(out[1], [0.0, 0.0])


def test_pca_finds_the_axis_of_greatest_spread():
    # Points spread along x (wide) and a little along y.
    points = np.array([[-10.0, 1.0, 0.0], [10.0, 1.0, 0.0], [0.0, -2.0, 0.0]])
    mean, components, xy = pca_2d(points)
    assert np.allclose(mean, [0, 0, 0])
    assert np.allclose(np.abs(components[0]), [1, 0, 0], atol=0.01)
    assert np.allclose(np.abs(xy[:, 0]), [10, 10, 0], atol=0.1)


def test_pca_works_with_a_single_chunk():
    mean, components, xy = pca_2d(np.array([[1.0, 2.0, 3.0]]))
    assert components.shape == (2, 3)
    assert np.allclose(xy, 0)


def test_index_matches_the_shape_the_worker_expects():
    chunks = [Chunk("cv-1", "cv.md", "A", "one"), Chunk("cv-2", "cv.md", "B", "two")]
    index = build_index(chunks, "@cf/baai/bge-m3", np.array([[1.0, 0.0, 0.0], [0.0, 2.0, 0.0]]))
    assert index["dimensions"] == 3
    assert set(index["chunks"][0]) == {"id", "source", "heading", "text", "embedding", "xy"}
    assert np.isclose(np.linalg.norm(index["chunks"][1]["embedding"]), 1)
    assert len(index["projection"]["components"]) == 2
    assert len(index["projection"]["mean"]) == 3


def test_query_projected_in_the_worker_lands_where_the_chunk_did():
    """The Worker projects a query with (v - mean) . component; it must reproduce the chunk's xy."""
    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(5, 8))
    chunks = [Chunk(f"c-{i}", "cv.md", "", str(i)) for i in range(5)]
    index = build_index(chunks, "m", vectors)
    mean = np.array(index["projection"]["mean"])
    comps = np.array(index["projection"]["components"])
    for chunk in index["chunks"]:
        projected = (np.array(chunk["embedding"]) - mean) @ comps.T
        assert np.allclose(projected, chunk["xy"], atol=1e-3)


# --- Is the committed index.json still in step with data/profile/ and wrangler.jsonc? ---
# CI uses this to decide whether to spend AI quota re-embedding before a deploy.


def _index_for(chunks: list[Chunk], model: str = "@cf/baai/bge-m3") -> dict:
    return build_index(chunks, model, np.eye(len(chunks), 3))


CHUNKS = [
    Chunk(id="cv-0", source="cv.md", heading="Experience", text="Built dashboards."),
    Chunk(id="cv-1", source="cv.md", heading="Skills", text="Python, SQL."),
]


def test_fresh_index_is_not_stale():
    assert stale_reasons(CHUNKS, _index_for(CHUNKS), "@cf/baai/bge-m3") == []


def test_edited_text_makes_the_index_stale():
    edited = [CHUNKS[0], Chunk(id="cv-1", source="cv.md", heading="Skills", text="Python, SQL, Rust.")]
    assert stale_reasons(edited, _index_for(CHUNKS), "@cf/baai/bge-m3") == ["passages changed: cv-1"]


def test_added_or_removed_passages_make_the_index_stale():
    reasons = stale_reasons(CHUNKS[:1], _index_for(CHUNKS), "@cf/baai/bge-m3")
    assert reasons == ["passages changed: cv-1"]


def test_a_different_embedding_model_makes_the_index_stale():
    reasons = stale_reasons(CHUNKS, _index_for(CHUNKS, "@cf/old/model"), "@cf/baai/bge-m3")
    assert reasons == ["embedding model @cf/old/model, wrangler.jsonc says @cf/baai/bge-m3"]


def test_configured_model_is_read_from_wrangler_config(tmp_path):
    config = tmp_path / "wrangler.jsonc"
    config.write_text('{\n  // comment\n  "vars": { "EMBEDDING_MODEL": "@cf/baai/bge-m3" }\n}', encoding="utf-8")
    assert configured_model(config) == "@cf/baai/bge-m3"
