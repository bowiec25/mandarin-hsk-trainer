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
        ("高兴", "gao2xing4"),  # a wrong tone never counts against you (ADR 0019)
        ("高兴", "gáo xīng"),
    ],
)
def test_ways_to_type_it(recall, word, typed):
    assert right(recall[word], typed)


@pytest.mark.parametrize(
    ("word", "typed"),
    [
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


def test_er_and_liang_both_count_for_two(recall):
    """User, 2026-12-11: they share only "two", so the two-meanings rule missed them."""
    assert right(recall["二"], "liang3")
    assert right(recall["两"], "er4")


def test_toneless_drops_marks_and_numbers_but_keeps_u_umlaut():
    assert toneless("Gāo xìng") == "gao xing"
    assert toneless("gao1xing4 ba5") == "gaoxing ba"
    assert toneless("lǜ") == "lü"


@pytest.mark.parametrize(
    "typed", ["gao１xing４", "găo xìng", "gaˉo xiˋng", "gāo xi\u0307ng"]
)
def test_tones_in_any_form_never_count(recall, typed):
    """Code review, 2026-12-11: full-width numbers (keyboards), the breve look-alike
    and spacing tone marks used to slip through as wrong."""
    assert right(recall["高兴"], typed)


@pytest.mark.parametrize(
    ("word", "other"), [("时候", "次"), ("时候", "遍"), ("冷", "感冒")]
)
def test_the_same_first_meaning_alone_is_not_a_synonym(recall, word, other):
    """Code review, 2026-12-10: "time" is 时候 and 次 (three times); typing cì for 时候
    must not count."""
    assert other not in recall[word].fields["also"]


# -- whole sentences (ADR 0018) ----------------------------------------------------
from hsk_trainer.recall import sentence_forms, sentence_syllables, toneless

DAD = ("wǒ bà ba shì yī shēng。", "我爸爸是医生。")


def says(typed, sentence=DAD):
    pinyin, hanzi = sentence
    return grade(typed, sentence_forms(pinyin, hanzi), RECALL_SETTINGS).correct


def test_sentence_syllables_drop_punctuation():
    assert sentence_syllables("Nǐ hǎo, wǒ ài nǐ！") == ["nǐ", "hǎo", "wǒ", "ài", "nǐ"]


def test_the_banks_own_pinyin_comes_first():
    assert sentence_forms(*DAD)[0] == "wǒ bà ba shì yī shēng。"


@pytest.mark.parametrize(
    "typed",
    [
        "wǒ bà ba shì yī shēng",
        "wǒ bà ba shì yí shēng",  # a wrong tone never counts against you (ADR 0019)
        "wo3 ba4 ba shi4 yi2 sheng1",
        "wo3 baba shi yisheng",  # tones on some syllables only
        "wǒ bàba shì yīshēng.",  # spacing and punctuation don't matter
        "wo baba shi yisheng",  # no tones
        "wo3 ba4 ba shi4 yi1 sheng1",  # tone numbers, neutral left bare
        "wo3 ba4 ba5 shi4 yi1 sheng1",  # ... or as 5
        "WO BA BA SHI YI SHENG",
    ],
)
def test_ways_to_type_a_sentence_count(typed):
    assert says(typed)


@pytest.mark.parametrize(
    "typed",
    [
        "wo baba shi laoshi",  # another word: wrong (the judge may still say ok)
        "wo baba shi",  # missing words
        "我爸爸是医生",  # characters, not pinyin
    ],
)
def test_wrong_pinyin_does_not_count(typed):
    assert not says(typed)


def test_yi_and_bu_count_with_their_spoken_tones():
    tea = ("wǒ bù shì lǎo shī, wǒ yào yī bēi shuǐ。", "我不是老师，我要一杯水。")
    assert says("wo3 bu2 shi4 lao3 shi1 wo3 yao4 yi4 bei1 shui3", tea)  # spoken
    assert says("wǒ bú shì lǎo shī wǒ yào yì bēi shuǐ", tea)
    assert says("wo3 bu4 shi4 lao3 shi1 wo3 yao4 yi1 bei1 shui3", tea)  # dictionary


def test_yi_ge_with_a_neutral_ge_counts():
    friend = ("wǒ yǒu yī gè péng you。", "我有一个朋友。")
    assert says("wǒ yǒu yí ge péng you", friend)
    assert says("wo3 you3 yi2 ge peng2 you", friend)
    assert says("wo3 you3 yi2 ge5 peng2 you5", friend)
    assert says("wǒ yǒu yí gè péng you", friend)


def test_u_umlaut_can_be_typed_as_v():
    green = ("lǜ chá。", "绿茶。")
    assert says("lv4 cha2", green)
    assert says("lü4 cha2", green)
    assert says("lv cha", green)


def test_half_toned_answers_count():
    """ADR 0019: the grader drops tones from both sides, so any mix matches."""
    assert says("wǒ baba shi yisheng")


def test_the_list_stays_short_for_long_sentences():
    long = " ".join(["bù", "shì"] * 10)  # 10 tone-change syllables
    assert len(sentence_forms(long, "不是" * 10)) < 200


def test_spoken_tones_only_for_yi_and_bu_themselves():
    """医 is always yī: yí there isn't 一 changing in speech, so it isn't listed (the
    grader still accepts it, as tones never count: ADR 0019)."""
    assert "wo3 ba4 ba shi4 yi2 sheng1" not in sentence_forms(*DAD)
    assert says("wo3 ba4 ba shi4 yi2 sheng1")


def test_spoken_tones_left_out_when_characters_dont_line_up():
    """哪儿 as one syllable "nǎr": no telling which syllable is 一, so only the bank\'s
    tones count (the judge can still accept the spoken one)."""
    forms = sentence_forms("nǎr yǒu yī gè", "哪儿有一个")
    assert "nar3 you3 yi2 ge4" not in forms
    assert "nar3 you3 yi1 ge4" in forms
    assert sentence_forms("nǎr yǒu yī gè", "") != []  # no characters: still works


def test_no_syllables_no_forms():
    assert sentence_forms("。！") == []
