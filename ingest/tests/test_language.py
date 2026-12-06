"""Catch answers written in the wrong language: Catalan words in a Spanish answer, or the reverse.
The eval and the recording test use it; it only needs to spot clear drift, not identify languages."""

from ingest.language import wrong_language


def test_a_clean_spanish_answer_passes():
    assert wrong_language("Jon domina JavaScript, Python y SQL, y también TypeScript [1].", "es") == []


def test_a_spanish_answer_that_drifts_into_catalan_fails():
    answer = "Jon domina las següents tecnologies: JavaScript, Python i SQL, amb TypeScript [1]."
    assert wrong_language(answer, "es") == ["amb", "i", "següents"]


def test_a_catalan_answer_with_spanish_words_fails():
    assert wrong_language("Jon va estudiar Informàtica y trabaja con datos [1].", "ca") == ["con", "y"]


def test_one_marker_alone_is_not_enough():
    # Proper names cross languages: "Universitat Rovira i Virgili" in a Spanish answer is fine.
    assert wrong_language("Estudió en la Universitat Rovira i Virgili [1].", "es") == []


def test_markers_match_whole_words_only():
    assert wrong_language("Ambición y talento, con iniciativa [1].", "es") == []


def test_other_languages_are_not_checked():
    assert wrong_language("Jon amb i següents", "en") == []
