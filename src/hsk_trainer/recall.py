"""English -> pinyin (ADR 0016): turn word cards into "type the pinyin" cards.

Pure functions, no files. Every accepted way to type the pinyin is worked out here, so
the generic grader marks it exactly and no judge is needed: code can check it.
"""

import re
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


_TONE_NUMBER = re.compile(r"(?<=[a-zü])[0-5]")
_SPACING_TONES = dict.fromkeys(map(ord, "ˉˊˇˋ˙"))  # what pinyin / zhuyin keyboards type
_UMLAUT = "\u0308"  # the dots of ü: a letter, not a tone


def toneless(text: str) -> str:
    """Pinyin with its tones dropped, in any form (ADR 0019: a tone never makes an
    answer wrong): marks, look-alikes (ă), spacing marks (ˇ) and numbers, also
    full-width ones (１): "Gāo xìng" -> "gao xing", "gao1xing4" -> "gaoxing".
    The dots of ü stay. The grader runs it on both sides (RECALL_SETTINGS.fold)."""
    text = unicodedata.normalize("NFKC", text).translate(_SPACING_TONES)
    text = "".join(
        ch
        for ch in unicodedata.normalize("NFD", text)
        if not unicodedata.combining(ch) or ch == _UMLAUT
    )
    return _TONE_NUMBER.sub("", unicodedata.normalize("NFC", text).lower())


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
    """Every accepted way to type a reading: tone marks, numbers or none, ü as ü or v.
    (The grader also ignores spaces, capitals and, with RECALL_SETTINGS, the tones.)"""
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


# Words that mean the same but share only one shown meaning (二 "two, 2"; 两 "two,
# both, a couple of"), so the two-meanings rule below would miss them.
SAME_MEANING = (frozenset("二两"),)


def _fits(mine: str, other: str, english: dict[str, dict[str, None]]) -> bool:
    """Could the same English mean both words (happy: 高兴, 开心)? At least two of the
    shown meanings in common, or a pair in SAME_MEANING. The same first meaning alone
    isn't enough: "time" is 时候 (a moment) and 次 (three times), so 次 would pass for
    时候."""
    if mine == other:
        return False
    if frozenset((mine, other)) in SAME_MEANING:
        return True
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


# -- whole sentences (ADR 0018): see the English, type the sentence in pinyin ----------

# Tone changes in speech (sandhi) that learners type. The bank writes the dictionary
# tone; the spoken one counts too, but only where speech really changes it:
# - 不 bù -> bú before a 4th tone (不是 bú shì; not 不好, 不喝);
# - 一 yī -> yí before a 4th tone (一个 yí gè), yì before tones 1-3 (一杯 yì bēi); it
#   stays yī last, as an ordinal (第一) and in numbers and dates (十一, 一月);
# - the measure word 个 gè is usually said neutral: 一个 yí ge.
# Only for these characters: 医 is always yī.
_HANZI = re.compile(r"[\u3400-\u9fff]")
_MARKED = {("yi", "2"): "yí", ("yi", "4"): "yì", ("bu", "2"): "bú"}
_NUMBERS = set("零一二两三四五六七八九十百千万第")
_DATES = set("月日号")


def _spoken(chars: list[str], split: list[tuple[str, str]], i: int) -> list[str]:
    """The spoken tones syllable `i` may also be typed with ("" = neutral)."""
    char, (plain, tone) = chars[i], split[i]
    if char == "个" and (plain, tone) == ("ge", "4"):
        return [""]
    if i + 1 >= len(split) or char not in ("一", "不"):
        return []
    after, before = split[i + 1][1], chars[i - 1] if i else ""
    if char == "不" and (plain, tone) == ("bu", "4"):
        return ["2"] if after == "4" else []
    if (plain, tone) != ("yi", "1") or before in _NUMBERS:
        return []
    if chars[i + 1] in _NUMBERS or chars[i + 1] in _DATES:
        return []
    return {"4": ["2"], "1": ["4"], "2": ["4"], "3": ["4"]}.get(after, [])


MAX_SANDHI = 3  # tone-change syllables varied per sentence (keeps the list short)


def sentence_syllables(pinyin: str) -> list[str]:
    """The syllables of a sentence's pinyin, punctuation dropped:
    "wǒ ài nǐ。" -> ["wǒ", "ài", "nǐ"]."""
    text = unicodedata.normalize("NFC", pinyin)
    return [w.lower() for w in re.findall(r"[^\W\d_]+", text)]


def sentence_forms(pinyin: str, hanzi: str = "") -> list[str]:
    """Every accepted way to type a whole sentence: tone marks, tone numbers (a neutral
    tone with or without 5) or no tones, ü as ü or v, and 一 / 不 with their spoken
    tones where speech changes them (see _spoken; only when `hanzi`, the characters,
    line up one per syllable, so each syllable's character is known; 哪儿 as "nǎr"
    doesn't). The first is the bank's own pinyin as written, punctuation and all
    (shown to mark against; the grader ignores punctuation). The grader drops the tones
    from both sides (RECALL_SETTINGS.fold, ADR 0019), so a half-toned or wrong-toned
    answer still matches."""
    syllables = sentence_syllables(pinyin)
    if not syllables:
        return []
    split = [_split_tone(s) for s in syllables]
    chars = _HANZI.findall(hanzi)
    if len(chars) != len(syllables):
        chars = [""] * len(syllables)  # can't tell which syllable is 一 / 不
    choices = []  # per syllable: (marked, numbered) options
    varied = 0
    for i, (syllable, (plain, tone)) in enumerate(zip(syllables, split, strict=True)):
        options = [(syllable, plain + tone)]
        spoken = _spoken(chars, split, i)
        if spoken and varied < MAX_SANDHI:
            varied += 1
            options += [(_MARKED.get((plain, t), plain), plain + t) for t in spoken]
        choices.append(options)
    plain = " ".join(p for p, _ in split)
    forms = [unicodedata.normalize("NFC", pinyin.strip()), " ".join(syllables)]
    for combo in product(*choices):
        forms.append(" ".join(m for m, _ in combo))
        numbered = [n for _, n in combo]
        forms.append(" ".join(numbered))
        forms.append(  # a neutral tone typed as 5
            " ".join(n if n[-1].isdigit() else n + "5" for n in numbered)
        )
    forms.append(plain)
    forms += ["v".join(f.split("ü")) for f in forms if "ü" in f]
    return list(dict.fromkeys(forms))
