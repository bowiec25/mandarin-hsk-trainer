"""English -> pinyin (ADR 0016): what is shown, and which typed pinyin counts."""

import pytest

from hsk_trainer.quiz_setup import ANSWERS_FILE, RECALL_SETTINGS, with_answers
from hsk_trainer.recall import recall_cards
from quizkit.blocks.grader import grade


@pytest.fixture(scope="module")
def recall(real_cards):
    everyone = with_answers(real_cards, ANSWERS_FILE)
    return {c.id: c for c in recall_cards(everyone, everyone)}


def right(card, typed):
    return grade(typed, card.answers, RECALL_SETTINGS).correct


@pytest.mark.parametrize(
    ("word", "typed"),
    [
        ("高兴", "gāo xìng"),
        ("高兴", "gaoxing"),
        ("高兴", "Gao1 Xing4"),
        ("高兴", "gao1xing"),  # a tone left out is fine, syllable by syllable
        ("妈妈", "ma1ma5"),
        ("绿茶", "lvcha"),
        ("绿茶", "lü4 cha2"),
        ("哪儿", "nar"),
        ("哪儿", "na3er"),
        ("安静", "an jing"),
        ("听", "ting1"),
        ("还", "hai2"),
    ],
)
def test_ways_to_type_it(recall, word, typed):
    assert right(recall[word], typed)


@pytest.mark.parametrize(
    ("word", "typed"),
    [
        ("高兴", "gao2xing4"),  # a tone you type must be right
        ("高兴", "gaoxin"),  # no typo forgiveness: another syllable
        ("安静", "jing"),  # "an" is a syllable, not the English article
        ("绿茶", "lucha"),
        ("高兴", "happy"),
        ("高兴", "高兴"),
        ("你", "nin"),  # 您 is asked as "you polite"
    ],
)
def test_what_does_not_count(recall, word, typed):
    assert not right(recall[word], typed)


def test_the_usual_reading_comes_first_without_surname_copies(recall):
    assert recall["听"].answers[0] == "tīng / yǐn"
    assert recall["还"].answers[0] == "hái / huán"


def test_the_english_never_gives_the_pinyin_away(recall):
    assert "mama" not in recall["妈妈"].fields["english"]
    assert "baozi" not in recall["包子"].fields["english"]


def test_every_word_can_be_asked_and_answered(recall, real_cards):
    assert len(recall) == len(real_cards)
    for card in recall.values():
        assert card.fields["english"]
        assert right(card, card.answers[0].split(" / ")[0]), card.id


def test_a_word_that_fits_the_same_english_counts(recall):
    assert right(recall["高兴"], "kaixin")
    assert "开心" in recall["高兴"].fields["also"]
    assert recall["绿茶"].fields["also"] == ""


@pytest.mark.parametrize(
    ("word", "other"), [("时候", "次"), ("时候", "遍"), ("冷", "感冒")]
)
def test_the_same_first_meaning_alone_is_not_a_synonym(recall, word, other):
    """Code review, 2026-12-10: "time" is 时候 and 次 (three times); typing cì for 时候
    must not count."""
    assert other not in recall[word].fields["also"]
