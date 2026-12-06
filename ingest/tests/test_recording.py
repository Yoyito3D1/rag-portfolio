"""docs/recorded.json lets the page show real answers when the Worker can't be reached
(a network block, the free daily quota running out). It is served by GitHub Pages with the page."""

import json
from pathlib import Path

import pytest

from ingest import recording as rec
from ingest.language import wrong_language

ROOT = Path(__file__).resolve().parents[2]
RECORDED = ROOT / "docs" / "recorded.json"
QUESTIONS = ROOT / "eval" / "questions.json"

CORPUS = {
    "embeddingModel": "@cf/baai/bge-m3",
    "dimensions": 1024,
    "createdAt": "2026-12-05T10:00:00+00:00",
    "chunks": [{"id": "cv-0", "source": "cv.md", "heading": "Experience", "text": "Built dashboards.", "xy": [0, 0]}],
}


def trace(answer: str = "Alex built dashboards [1].", hit: str = "cv-0") -> dict:
    return {"question": "q", "retrieval": {"hits": [{"id": hit, "score": 0.8}]}, "generation": {"answer": answer}}


def test_build_keeps_the_corpus_and_one_trace_per_question():
    out = rec.build(CORPUS, {"What did Alex build?": trace()}, recorded_at="2026-12-05T11:00:00+00:00")
    assert out["recordedAt"] == "2026-12-05T11:00:00+00:00"
    assert out["corpus"] == CORPUS
    assert out["traces"] == {"What did Alex build?": trace()}


def test_recording_is_stale_when_the_index_or_the_examples_change():
    recording = rec.build(CORPUS, {"What did Alex build?": trace()}, recorded_at="now")
    assert not rec.is_stale(recording, CORPUS["createdAt"], ["What did Alex build?"])
    assert rec.is_stale(recording, "2026-12-06T00:00:00+00:00", ["What did Alex build?"])
    assert rec.is_stale(recording, CORPUS["createdAt"], ["Something else?"])
    assert rec.is_stale(None, CORPUS["createdAt"], ["What did Alex build?"])


def test_problems_finds_hits_missing_from_the_corpus():
    recording = rec.build(CORPUS, {"q": trace(hit="cv-9")}, recorded_at="now")
    assert rec.problems(recording) == ["q: cites cv-9, which is not in the recorded corpus"]


def test_problems_finds_private_data_in_a_recorded_answer():
    recording = rec.build(CORPUS, {"q": trace(answer="Call him on +34 612 345 678.")}, recorded_at="now")
    assert rec.problems(recording) == ["q: answer contains phone: +34 612 345 678"]


# --- fitness function on the committed file ---------------------------------------------------


@pytest.mark.skipif(not RECORDED.exists(), reason="no recording yet")
def test_committed_recording_is_consistent_and_clean():
    assert rec.problems(json.loads(RECORDED.read_text(encoding="utf-8"))) == []


@pytest.mark.skipif(not RECORDED.exists(), reason="no recording yet")
def test_committed_recording_answers_in_the_language_of_each_question():
    # --if-stale doesn't re-record after a prompt change, so check the published answers directly.
    # Languages come from eval/questions.json; examples that aren't eval questions are skipped.
    languages = {c["question"]: c["language"] for c in json.loads(QUESTIONS.read_text(encoding="utf-8")) if "language" in c}
    traces = json.loads(RECORDED.read_text(encoding="utf-8"))["traces"]
    drift = {
        question: words
        for question, trace in traces.items()
        if (words := wrong_language(trace["generation"]["answer"], languages.get(question, "")))
    }
    assert drift == {}
