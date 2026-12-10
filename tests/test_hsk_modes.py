"""The 8 HSK quiz modes, written as config."""

import pytest

from hsk_trainer.modes import HSK_MODES
from quizkit.models import Card
from quizkit.modes import MissingFieldError, build_question

AI = Card(
    id="hsk1-ai",
    fields={"hanzi": "爱", "pinyin": "ài"},
    answers=["to love", "love"],
    level=1,
)


def test_the_eight_modes_exist():
    assert set(HSK_MODES) == {
        "char", "char_pinyin", "char_sentence", "full", "english_pinyin",
        "translate", "translate_pinyin", "english_pinyin_sentence",
    }  # fmt: skip
    assert HSK_MODES["full"].show == ["hanzi", "pinyin", "sentence", "sentence_pinyin"]


def test_char_mode_shows_only_hanzi():
    q = build_question(AI, HSK_MODES["char"])
    assert q.shown == {"hanzi": "爱"}


def test_char_pinyin_mode():
    q = build_question(AI, HSK_MODES["char_pinyin"])
    assert q.shown == {"hanzi": "爱", "pinyin": "ài"}


def test_sentence_modes_need_sentences_first():
    # Sentences arrive in M4; until then these modes must fail clearly, not silently.
    with pytest.raises(MissingFieldError, match="sentence"):
        build_question(AI, HSK_MODES["full"])


def test_translate_modes_take_the_answer_from_the_sentence():
    """ADR 0012: the expected answer is the sentence's English, not the word's."""
    assert HSK_MODES["translate"].show == ["sentence"]
    assert HSK_MODES["translate_pinyin"].show == ["sentence", "sentence_pinyin"]
    for name in ("translate", "translate_pinyin"):
        assert HSK_MODES[name].answer_from == "sentence"
    for name in ("char", "char_pinyin", "char_sentence", "full"):
        assert HSK_MODES[name].answer_from == "card"


def test_word_modes_share_one_skill_and_translate_modes_another():
    """ADR 0013: progress is kept per word and skill, set in config (no if mode ==)."""
    for name in ("char", "char_pinyin", "char_sentence", "full"):
        assert HSK_MODES[name].skill == "recognise", name
    for name in ("translate", "translate_pinyin"):
        assert HSK_MODES[name].skill == "sentence", name
    assert HSK_MODES["english_pinyin"].skill == "recall"  # harder: its own boxes


def test_english_pinyin_sentence_mode():
    """ADR 0018: the English of a bank sentence is shown; its own skill and boxes."""
    mode = HSK_MODES["english_pinyin_sentence"]
    assert mode.show == ["sentence_english"]
    assert mode.answer_from == "sentence"
    assert mode.skill == "sentence_recall"
