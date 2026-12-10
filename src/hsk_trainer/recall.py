"""English -> pinyin (ADR 0016): turn word cards into "type the pinyin" cards.

Pure functions, no files. Every accepted way to type the pinyin is worked out here, so
the generic grader marks it exactly and no judge is needed: code can check it.
"""

import unicodedata
from functools import cache
from itertools import product

from pypinyin import Style, lazy_pinyin

from quizkit.models import Card

SHOW_MEANINGS = 4  # how many English meanings the question shows
_TONES = {"̄": "1", "́": "2", "̌": "3", "̀": "4"}


def _split_tone(syllable: str) -> tuple[str, str]:
    """ "hǎo" -> ("hao", "3"); a neutral syllable has no tone: "ma" -> ("ma", "")."""
    tone, letters = "", []
    for ch in unicodedata.normalize("NFD", syllable.lower()):
        if ch in _TONES:
            tone = _TONES[ch]
        else:
            letters.append(ch)  # the dots of ü stay
    return unicodedata.normalize("NFC", "".join(letters)), tone


def readings(card: Card) -> list[str]:
    """The card's readings, without capital-letter copies (surnames), the usual one
    first: "yǐn / tīng" -> ["tīng", "yǐn"]."""
    return list(_readings(card.fields["hanzi"], card.fields["pinyin"]))


@cache
def _readings(hanzi: str, pinyin: str) -> tuple[str, ...]:
    found = dict.fromkeys(r.strip().lower() for r in pinyin.split("/"))
    usual = "".join(lazy_pinyin(hanzi, style=Style.TONE))
    return tuple(sorted(found, key=lambda r: r.replace(" ", "") != usual))


def _syllable_forms(syllable: str) -> list[str]:
    """Ways to type one syllable: the tone as a mark, as a number, or left out."""
    plain, tone = _split_tone(syllable)
    forms = [syllable, plain]
    forms += [plain + tone] if tone else [plain + "5", plain + "0"]
    if "ü" in plain:
        forms += ["v".join(plain.split("ü")) + t for t in ("", tone)]
    if plain == "r":  # 哪儿: "nar" or "na er"
        forms += ["er", "er2", "ér"]
    return list(dict.fromkeys(forms))


def typed_forms(reading: str) -> list[str]:
    """Every accepted way to type a reading. Tones are optional, syllable by syllable;
    a tone you do type must be right. (The grader ignores spaces and capitals.)"""
    return [" ".join(p) for p in product(*map(_syllable_forms, reading.split()))]


def _plain(text: str) -> str:
    return "".join(_split_tone(s)[0] for s in text.replace("-", " ").split())


def meanings(card: Card) -> list[str]:
    """The English to show, leaving out any that gives the pinyin away ("mama")."""
    away = {_plain(r) for r in readings(card)}
    away |= {_plain(s) for r in readings(card) for s in r.split()}
    kept = [a for a in card.answers if _plain(a) not in away]
    return (kept or card.answers)[:SHOW_MEANINGS]


def recall_cards(cards: list[Card], everyone: list[Card]) -> list[Card]:
    """`cards` asked the other way round: show `english`, accept the pinyin of the word,
    or of a word in `everyone` that fits the same English (see _fits)."""
    english = {c.id: {m.lower(): None for m in meanings(c)} for c in everyone}
    return [
        _recall_card(c, [o for o in everyone if _fits(c.id, o.id, english)])
        for c in cards
    ]


def _fits(mine: str, other: str, english: dict[str, dict[str, None]]) -> bool:
    """Could the same English mean both words (happy: 高兴, 开心)? At least two of the
    shown meanings in common. The same first meaning alone isn't enough: "time" is
    时候 (a moment) and 次 (three times), so 次 would pass for 时候."""
    if mine == other:
        return False
    return len(english[mine].keys() & english[other].keys()) >= 2


def _recall_card(card: Card, synonyms: list[Card]) -> Card:
    """answers[0] is the word's own pinyin as written; `also` names the synonyms."""
    own = readings(card)
    accepted = [" / ".join(own)]
    for reading in own + [r for s in synonyms for r in readings(s)]:
        accepted += typed_forms(reading)
    also = ", ".join(f"{s.fields['hanzi']} ({readings(s)[0]})" for s in synonyms)
    return Card(
        id=card.id,
        fields={**card.fields, "english": "; ".join(meanings(card)), "also": also},
        answers=list(dict.fromkeys(accepted)),
        level=card.level,
    )
