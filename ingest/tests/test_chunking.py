from ingest.chunking import Chunk, chunk_document, merge_small_sections, pack, split_long_text, split_sections

DOC = """Intro line before any heading.

# Experience
## Acme Corp
Built dashboards.

## Globex
Automated reports.

# Skills
Python, TypeScript.
"""


def test_sections_follow_the_heading_hierarchy():
    assert split_sections(DOC) == [
        ("", "Intro line before any heading."),
        ("Experience > Acme Corp", "Built dashboards."),
        ("Experience > Globex", "Automated reports."),
        ("Skills", "Python, TypeScript."),
    ]


def test_empty_sections_are_skipped():
    assert split_sections("# Only a heading\n\n# Another\ntext") == [("Another", "text")]


def test_pack_never_exceeds_the_limit_unless_a_piece_is_already_too_big():
    assert pack(["aaa", "bbb", "ccc"], 7, " ") == ["aaa bbb", "ccc"]
    assert pack(["x" * 10, "y"], 5, " ") == ["x" * 10, "y"]


def test_short_text_stays_whole():
    assert split_long_text("short", max_chars=100) == ["short"]


def test_long_text_splits_on_paragraphs_then_sentences():
    para_a = "A" * 40
    long_para = "One sentence here. " * 6  # ~114 chars, must be split by sentence
    pieces = split_long_text(f"{para_a}\n\n{long_para.strip()}", max_chars=60)
    assert pieces[0] == para_a
    assert all(len(p) <= 60 for p in pieces)
    assert "".join(pieces).replace(" ", "").replace("\n", "") == (para_a + long_para).replace(" ", "")


def test_chunks_get_stable_ids_source_and_heading():
    chunks = chunk_document("cv.md", DOC)
    assert [c.id for c in chunks] == ["cv-1", "cv-2", "cv-3"]
    # Acme and Globex are tiny siblings, so they share one chunk under "Experience".
    assert chunks[1] == Chunk(
        id="cv-2", source="cv.md", heading="Experience", text="Acme Corp: Built dashboards.\n\nGlobex: Automated reports."
    )


def test_tiny_sibling_sections_are_merged_under_their_parent():
    sections = [
        ("Skills > Languages", "Python, SQL."),
        ("Skills > Cloud", "Docker."),
        ("Projects > Big one", "x" * 300),
        ("Projects > Small", "Tiny."),
    ]
    assert merge_small_sections(sections, min_chars=50, max_chars=200) == [
        ("Skills", "Languages: Python, SQL.\n\nCloud: Docker."),
        ("Projects > Big one", "x" * 300),
        ("Projects > Small", "Tiny."),  # its only sibling is big, so it stays on its own
    ]


def test_merging_stops_at_max_chars_and_at_a_new_parent():
    sections = [("A > 1", "a" * 30), ("A > 2", "b" * 30), ("A > 3", "c" * 30), ("B > 1", "d")]
    merged = merge_small_sections(sections, min_chars=50, max_chars=80)
    assert [h for h, _ in merged] == ["A", "A > 3", "B > 1"]


def test_heading_is_embedded_with_the_text_for_context():
    chunk = Chunk(id="x", source="cv.md", heading="Experience > Acme Corp", text="Built dashboards.")
    assert chunk.text_for_embedding == "Experience > Acme Corp\nBuilt dashboards."
