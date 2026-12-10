"""The 8 HSK quiz modes, as config (not if-branches)."""

from quizkit.modes import Mode

HSK_MODES: dict[str, Mode] = {
    m.name: m
    for m in [
        Mode(name="char", show=["hanzi"], skill="recognise"),
        Mode(name="char_pinyin", show=["hanzi", "pinyin"], skill="recognise"),
        Mode(name="char_sentence", show=["hanzi", "sentence"], skill="recognise"),
        Mode(
            name="full",
            show=["hanzi", "pinyin", "sentence", "sentence_pinyin"],
            skill="recognise",
        ),
        # The other way round: see the English, type the pinyin (ADR 0016).
        Mode(
            name="english_pinyin",
            show=["english"],
            answer_from="field",
            skill="recall",
        ),
        # Translate a whole sentence; the answer is its English (ADR 0012).
        Mode(
            name="translate",
            show=["sentence"],
            answer_from="sentence",
            skill="sentence",
        ),
        Mode(
            name="translate_pinyin",
            show=["sentence", "sentence_pinyin"],
            answer_from="sentence",
            skill="sentence",
        ),
        # The other way round: see a sentence's English, type it in pinyin (ADR 0018).
        Mode(
            name="english_pinyin_sentence",
            show=["sentence_english"],
            answer_from="sentence",
            skill="sentence_recall",
        ),
    ]
}

# How each mode is named on the web page: what you see, and what you type. The terminal
# keeps the short names (`--mode translate`).
MODE_LABELS: dict[str, str] = {
    "char": "Words: the character",
    "char_pinyin": "Words: character + pinyin",
    "char_sentence": "Words: character + example sentence",
    "full": "Words: character, pinyin + example sentence",
    "english_pinyin": "Words: English → type the pinyin",
    "translate": "Sentences: translate",
    "translate_pinyin": "Sentences: translate, with pinyin",
    "english_pinyin_sentence": "Sentences: English → type the pinyin",
}


def mode_hint(name: str) -> str:
    """What you'll type in this mode, in one line."""
    if name == "english_pinyin_sentence":
        return (
            "You'll type the whole sentence in pinyin. Tones are optional (all or "
            "none), but a tone you type must be right. ü = v. Another right way to "
            "say it counts too."
        )
    if HSK_MODES[name].answer_from == "sentence":
        return "You'll type what the whole sentence means in English."
    if HSK_MODES[name].answer_from == "field":
        return (
            "You'll type the word's pinyin. Tones are optional: gaoxing, gao1xing4 "
            "and gāo xìng all count, but a tone you type must be right. ü = v."
        )
    return "You'll type the word's meaning in English (any sentence is a hint)."
