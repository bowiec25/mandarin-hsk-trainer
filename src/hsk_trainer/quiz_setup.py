"""The shared HSK quiz setup: build everything one quiz needs (ADR 0014).

Used by both front ends, the terminal (`cli.py`) and the web page, so neither copies
the other. It prints nothing and reads no keys: notes come back as text, and a setup
problem is a `SetupError` with the lines to show. Glue, not a block (like `cli.py`).
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum, auto
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from hsk_trainer.blocks.answer_writer import ANSWERS_FILE, AnswerFileError, load_answers
from hsk_trainer.blocks.live_sentences import LiveSentences
from hsk_trainer.blocks.sentence_bank import (
    REMOVED_FILE,
    SEEN_FILE,
    RemovedListError,
    SentenceBank,
)
from hsk_trainer.blocks.sentence_writer import (
    SENTENCES_FILE,
    Sentence,
    SentenceFileError,
)
from hsk_trainer.modes import HSK_MODES
from hsk_trainer.recall import (
    readings,
    recall_cards,
    sentence_forms,
    toneless,
    typed_forms,
)
from quizkit.blocks.deck_builder import build_deck
from quizkit.blocks.engine import Attempt, QuizResult, QuizSession
from quizkit.blocks.grader import GradeSettings, clean, grade
from quizkit.blocks.judge import GIST_MAX_CHARS, GIST_RUBRIC, ClaudeJudge
from quizkit.blocks.leitner import DEFAULT_RULE
from quizkit.blocks.progress_store import BoxState, ProgressFileError, ProgressStore
from quizkit.files import load_cards
from quizkit.models import Card, Judge, Question, Verdict
from quizkit.modes import Mode
from quizkit.progress import SkillStats, save_attempt, skill_stats

# Found from this file, so `hsk` works from any folder (src/hsk_trainer/ -> root).
# Assumes it runs from the repo (`uv run hsk`), not from an installed wheel.
ROOT = Path(__file__).resolve().parents[2]
CARDS_FILE = ROOT / "data" / "processed" / "cards.jsonl"
JUDGE_CACHE = ROOT / "data" / "judge_cache.jsonl"  # gitignored: verdicts, not source
PROGRESS_FILE = ROOT / "data" / "progress.db"  # gitignored: your own progress
RULE = DEFAULT_RULE  # the Leitner boxes: the quiz moves cards by it, stats shows it
SETTINGS = GradeSettings()
# A random draw, skewed slightly to words you miss more often than you get right
# (ADR 0020, the longevity trainer's rule): weight 1 + MISS_STEP per net miss, at most
# MAX_WEIGHT. Missed once: 1.25x; then right once: back to 1x; 2+ net misses: 1.5x.
MISS_STEP = 0.25
MAX_WEIGHT = 1.5


def miss_weights(boxes: dict[str, BoxState]) -> dict[str, float]:
    """The draw weights from your saved boxes: only words with more misses than rights
    (every other word is weight 1)."""
    return {
        cid: min(MAX_WEIGHT, 1 + MISS_STEP * (b.wrong - b.right))
        for cid, b in boxes.items()
        if b.wrong > b.right
    }


# Sentences: no typo forgiveness. A 1-2 letter change can flip the meaning
# ("I don't like" -> "I do like"); near-misses go to the gist judge instead.
TRANSLATE_SETTINGS = GradeSettings(allow_typos=False)
# Pinyin: one letter makes another word, and "an" is a syllable, not an article.
# Tones never make an answer wrong (user, 2026-12-11: "I don't care about tones,
# don't want to be wrong on tones"; ADR 0019): they're dropped from both sides.
RECALL_SETTINGS = GradeSettings(allow_typos=False, ignore_leading=(), fold=toneless)
# The only HSK part of the judge: what the quiz is about (ADR 0007).
JUDGE_SUBJECT = (
    "Chinese vocabulary for learners of HSK 3.0, bands 1-3. The learner sees a "
    "Chinese word and types its English meaning."
)
# The translate modes' subject; the sentence eval set uses the same one (ADR 0012).
TRANSLATE_SUBJECT = (
    "Chinese example sentences for learners of HSK 3.0, bands 1-3. The learner sees "
    "a Chinese sentence and types what it means in English."
)
# English -> pinyin for a whole sentence (ADR 0018): what the judge is told, and its
# rules. Mandarin-specific, so it lives here, not in the generic judge block.
SENTENCE_PINYIN_SUBJECT = (
    "Chinese example sentences for learners of HSK 3.0, bands 1-3. The learner sees "
    "an English sentence and types it in Mandarin, in pinyin."
)
SENTENCE_PINYIN_RUBRIC = """\
would a fair teacher accept it as a correct way to say the English in Mandarin?

Accept:
- the accepted answer with different spacing
- any tones, right, wrong, partly typed or left out: tones never count here
- ü typed as v or u where that is usual
- a different but correct and natural Mandarin sentence with the same meaning: \
other words, word order or measure words

Reject:
- a missing, extra or wrong word that changes or breaks the meaning
- ungrammatical Mandarin, even if each word is right
- English, characters instead of pinyin, or a copy of what was shown

If you are unsure the Mandarin is correct, say it is wrong."""
SENTENCE_PINYIN_MAX_CHARS = 300  # a sentence in pinyin with tone numbers runs long
PLAYABLE_MODES = tuple(HSK_MODES)
# From the bank, not the card. "sentence_english" = the English shown as the question
# (english_pinyin_sentence, ADR 0018).
SENTENCE_FIELDS = ("sentence", "sentence_pinyin", "sentence_english")
SHOW_ANSWERS = 4  # how many accepted answers to show after a wrong one

# Your own mark on a translation (ADR 0012): the same words in every front end.
GOT_THE_GIST = Verdict(correct=True, reason="you got the gist", source="self")
SAID_IT = Verdict(correct=True, reason="you said it right", source="self")
MISSED_IT = Verdict(correct=False, reason="you missed it", source="self")
NOT_MARKED = Verdict(correct=False, reason="not marked", source="not_checked")
GIST_QUESTION = "Did you get the gist?"
SAID_IT_QUESTION = "Did you say it right?"  # English -> pinyin sentences
NO_SENTENCE = "no example sentence yet for this word"


def skip_note(word: str) -> str:
    """The note for a word a translate mode skipped (no usable sentence)."""
    return f"skipped {word}: no example sentence yet"


class _Default(Enum):
    """ "Not given": HskQuiz.session then uses the quiz's own prepare."""

    PREPARE = auto()


class SetupError(Exception):
    """The quiz can't start; `lines` say why and how to fix it, ready to show."""

    def __init__(self, *lines: str) -> None:
        super().__init__("\n".join(lines))
        self.lines = lines


@dataclass(frozen=True)
class QuizOptions:
    band: int = 1
    mode: str = "char"
    n: int = 10
    seed: int | None = None
    judge: bool = True  # ask Claude about answers the list misses
    live: bool = True  # new sentences from Claude as you play
    save: bool = True  # save answers + boxes; missed words come up more (ADR 0017)


@dataclass(frozen=True)
class QuizFiles:
    """Where everything is. Defaults are read when a QuizFiles is made, not at import,
    so tests can point them elsewhere. Your own files (progress, judge cache, seen
    sentences) also follow HSK_PROGRESS_FILE / HSK_JUDGE_CACHE / HSK_SEEN_FILE if set:
    the tests set them, so no test, not even one running the program in a separate
    process, touches the real ones."""

    cards: Path = field(default_factory=lambda: CARDS_FILE)
    answers: Path = field(default_factory=lambda: ANSWERS_FILE)
    sentences: Path = field(default_factory=lambda: SENTENCES_FILE)
    removed: Path = field(default_factory=lambda: REMOVED_FILE)  # ADR 0015
    seen: Path = field(default_factory=lambda: seen_file())
    progress: Path = field(default_factory=lambda: progress_file())
    judge_cache: Path = field(default_factory=lambda: judge_cache_file())


def seen_file() -> Path:
    """When each sentence was last shown: HSK_SEEN_FILE if set (tests), else
    data/sentence_seen.json."""
    return Path(os.environ.get("HSK_SEEN_FILE") or SEEN_FILE)


def progress_file() -> Path:
    """Your progress file: HSK_PROGRESS_FILE if set (tests), else data/progress.db."""
    return Path(os.environ.get("HSK_PROGRESS_FILE") or PROGRESS_FILE)


def judge_cache_file() -> Path:
    """The judge's cache: HSK_JUDGE_CACHE if set (tests), else data/judge_cache.jsonl."""
    return Path(os.environ.get("HSK_JUDGE_CACHE") or JUDGE_CACHE)


def mode_problem(mode: str) -> str | None:
    """Why `mode` can't be played, or None if it can (one message for every front end)."""
    if mode in PLAYABLE_MODES:
        return None
    return f"{mode!r} is not a mode. Try: {', '.join(PLAYABLE_MODES)}."


def readable(question: Question) -> dict[str, str]:
    """Each accepted answer, in the grader's normalised form -> as written for people.

    The grader compares normalised text ("haven't" -> "havent", "to love" -> "love");
    showing that would teach misspellings. Same order and de-duplication as the grader.
    """
    shown: dict[str, str] = {}
    for answer in question.accepted_answers:
        key = clean(answer, SETTINGS)
        if key and key not in shown:
            shown[key] = answer
    return shown


def with_answers(cards: list[Card], answers_file: Path) -> list[Card]:
    """Each card with its answers from answers.jsonl (the one answer list, ADR 0006).

    load_answers checks the file with the writer's own checker; Card re-checks each
    card. Raises ValueError (AnswerFileError is one) for a bad or incomplete file.
    """
    answers = load_answers(answers_file, cards)
    return [
        Card.model_validate({**c.model_dump(), "answers": answers[c.id]}) for c in cards
    ]


def _accepted(verdict: Verdict) -> str:
    """The headline when a verdict said yes: your own mark, or the judge's."""
    if verdict.source == "self":
        return f"✅ {verdict.reason}"
    return f"✅ accepted by the Claude judge: {verdict.reason}"


def _why_not(verdict: Verdict | None, word: bool) -> list[str]:
    """The detail under a wrong answer: the judge's reason, or why nobody checked.
    Nothing for your own "no" (no judge was asked, so don't say "judge")."""
    if verdict is None or verdict.source == "self":
        return []
    if verdict.source == "not_checked":
        return [f"(judge {verdict.reason})" if word else f"({verdict.reason})"]
    return [f"judge: {verdict.reason}"]


def describe(attempt: Attempt, translating: bool) -> tuple[str, list[str]]:
    """What to say about a marked answer: a headline (✅ or ❌ ...) and detail lines
    (the judge's reason). The same words in every front end; each adds its own layout.
    Word modes show the accepted answers after a wrong one; translate modes show the
    English separately (SentencePart.after_translation)."""
    g, verdict = attempt.grade, attempt.verdict
    shown = readable(attempt.question)
    if g.correct and g.typo:
        typo = "✅ close enough (typo)"
        return (
            typo if translating else f"{typo}: {shown.get(g.matched, g.matched)}"
        ), []
    if g.correct:
        return "✅", []
    if verdict is not None and verdict.correct:
        return _accepted(verdict), []
    if translating:
        return "❌", _why_not(verdict, word=False)
    if HSK_MODES[attempt.question.mode].answer_from == "field":
        return f"❌ {attempt.question.accepted_answers[0]}", []  # not every spelling
    answers = list(shown.values())
    more = " …" if len(answers) > SHOW_ANSWERS else ""
    return f"❌ {'; '.join(answers[:SHOW_ANSWERS])}{more}", _why_not(verdict, word=True)


def unmarked(attempt: Attempt) -> Attempt:
    """The answer, "not marked": for leaving while it waits for your own mark. Saved
    like this, its box stays (nobody checked it), as in the terminal (ADR 0014).
    Only for an answer the list marked wrong: a right one stays right (ValueError).
    A new validated Attempt, as the engine's own_mark makes."""
    if attempt.grade.correct:
        raise ValueError("the answer list already marked this right: nothing to mark")
    return Attempt(
        question=attempt.question,
        typed=attempt.typed,
        grade=attempt.grade,
        verdict=NOT_MARKED,
    )


class SentencePart:
    """The sentence part of a question: shown under the word, or (translate modes)
    the question itself; its English after the answer (ADR 0011, 0012). New ones from
    Claude or banked ones, via live_sentences. Prints nothing: the last note and the
    last skipped word are kept for the front end to show. They (and `revealed`) are
    about the latest question only, so show a result before asking the next one."""

    def __init__(
        self,
        live: LiveSentences,
        fields: list[str],
        questions: list[Question],
        cards: dict[str, Card] | None = None,
    ) -> None:
        self.live = live
        # Which of SENTENCE_FIELDS the mode shows, in order. None of them = the
        # sentence only comes after the answer (ADR 0016).
        self.fields = fields
        self.questions = questions
        self.cards = cards or {}  # for the word line after a translation
        self.current: Sentence | None = None
        self.revealed = False  # the English was shown already (your own mark)
        self.note: str | None = None  # e.g. "Claude was slow: a banked sentence"
        self.skipped: str | None = None  # the word just skipped (no sentence)
        self.at = 0  # questions shown so far (the engine asks them in turn)

    def start(self) -> None:
        """Before the first question: start on its sentence."""
        if self.questions:
            self.live.prepare(self.questions[0].card_id)

    def fetch(self, question: Question) -> Sentence | None:
        """This question's sentence (`note` says if it wasn't a fresh one)."""
        shown = self.live.sentence_for(question.card_id)
        self.current = shown.sentence
        self.revealed = False
        self.note = shown.note
        # While you answer, the next word's sentence is being written.
        self.at += 1
        if self.at < len(self.questions):
            self.live.prepare(self.questions[self.at].card_id)
        return self.current

    def lines(self, sentence: Sentence) -> list[str]:
        """A sentence as shown under its word: the hanzi, and the pinyin if the mode
        shows it."""
        if "sentence_pinyin" in self.fields:
            return [sentence.hanzi, sentence.pinyin]
        return [sentence.hanzi]

    @property
    def producing(self) -> bool:
        """English -> pinyin (ADR 0018): the English is the question, the pinyin the
        answer. Otherwise the sentence is shown and its English is the answer."""
        return "sentence_english" in self.fields

    @property
    def mark_question(self) -> str:
        """What your own mark answers, when nobody else could check."""
        return SAID_IT_QUESTION if self.producing else GIST_QUESTION

    @property
    def yes_mark(self) -> Verdict:
        """Your own "yes"."""
        return SAID_IT if self.producing else GOT_THE_GIST

    def translate(self, question: Question) -> Question | None:
        """The engine's `prepare` for the translate modes: the word's question becomes
        its sentence's, with the English as the answer (or, producing, the English as
        the question and every way to type its pinyin as the answers). No usable
        sentence = skip."""
        self.skipped = None
        sentence = self.fetch(question)
        usable = sentence is not None and clean(sentence.english, SETTINGS)
        forms = (
            sentence_forms(sentence.pinyin, sentence.hanzi)
            if usable and self.producing
            else []
        )
        if not usable or (self.producing and not forms):
            self.skipped = next(iter(question.shown.values()))
            return None
        assert sentence is not None  # for the type checker: usable says so
        if self.producing:
            return Question(
                card_id=question.card_id,
                mode=question.mode,
                shown={"sentence_english": sentence.english},
                accepted_answers=forms,
            )
        shown = {"sentence": sentence.hanzi}
        if "sentence_pinyin" in self.fields:
            shown["sentence_pinyin"] = sentence.pinyin
        return Question(
            card_id=question.card_id,
            mode=question.mode,
            shown=shown,
            accepted_answers=[sentence.english],
        )

    def after_translation(self) -> list[str]:
        """After a translation: the English (unless shown), the pinyin if it was
        hidden, and the word the sentence was for. Producing: the characters and the
        pinyin (unless shown for your own mark), then the word."""
        if self.current is None:
            return []
        if self.producing:
            lines = [self.current.hanzi]
            if not self.revealed:
                lines.append(self.current.pinyin)
        else:
            lines = [] if self.revealed else [f"= {self.current.english}"]
        if "sentence_pinyin" not in self.fields and not self.producing:
            lines.append(self.current.pinyin)
        card = self.cards.get(self.questions[self.at - 1].card_id)
        if card is not None:
            meaning = "; ".join(card.answers[:SHOW_ANSWERS])
            lines.append(
                f"word: {card.fields['hanzi']} ({card.fields['pinyin']}) = {meaning}"
            )
        return lines

    def after_word(self, attempt: Attempt) -> list[str]:
        """After a word answer, right or wrong: whatever the question hid (ADR 0016).
        The word with its pinyin, then its sentence, the pinyin and the English. If
        the question had no sentence, this is what fetches it."""
        question = attempt.question
        lines = []
        card = self.cards.get(question.card_id)
        if card is not None and not {"hanzi", "pinyin"} <= question.shown.keys():
            lines.append(f"{card.fields['hanzi']} ({' / '.join(readings(card))})")
            if attempt.correct and card.fields.get("also"):  # English -> pinyin
                own = [f for r in readings(card) for f in typed_forms(r)]
                if not grade(attempt.typed, own, RECALL_SETTINGS).correct:
                    lines.append(
                        f"your word fits too; this one was {card.fields['hanzi']} "
                        f"(also possible: {card.fields['also']})"
                    )
        if not self.fields:
            self.fetch(question)
            if self.note:
                lines.append(f"({self.note})")
            if self.current is None:
                lines.append(f"({NO_SENTENCE})")
        if self.current is not None:
            if "sentence" not in self.fields:
                lines.append(self.current.hanzi)
            if "sentence_pinyin" not in self.fields:
                lines.append(self.current.pinyin)
            lines.append(f"= {self.current.english}")
        return lines

    def finish(self) -> list[str]:
        """End of the quiz: save sentences still being written; their notes."""
        return list(self.live.finish())


class Saver:
    """Saves each final answer and moves its box (ADR 0013); counts the moves."""

    def __init__(self, store: ProgressStore, skill: str) -> None:
        self.store, self.skill = store, skill
        self.up = self.back = self.stayed = 0

    def save(self, attempt: Attempt) -> str | None:
        """Save it; a problem comes back as a warning to show (the quiz goes on, and
        the next answer tries again: a busy file may have cleared by then)."""
        try:
            old, new = save_attempt(
                self.store, attempt, self.skill, datetime.now(UTC), RULE
            )
        except ValueError as err:  # ProgressFileError, or a bad saved row
            return f"⚠️ Couldn't save this answer: {err}"
        if new is not None:  # None: couldn't check, so the box didn't move
            before = old.box if old is not None else 1  # a new word starts at box 1
            if new.box > before:
                self.up += 1
            elif new.box < before:
                self.back += 1
            else:
                self.stayed += 1
        return None

    def summary(self) -> str | None:
        if not (self.up or self.back or self.stayed):
            return None
        word = "word" if self.up == 1 else "words"
        line = f"Boxes: {self.up} {word} moved up, {self.back} back to box 1"
        return line + (f", {self.stayed} stayed." if self.stayed else ".")


def end_lines(
    result: QuizResult,
    live: bool,
    saver: Saver | None,
    live_hint: str = "try --live",
) -> list[str]:
    """The end of a quiz: skipped, stopped early, the score, the boxes moved.
    `live_hint` is how this front end says "turn live sentences on"."""
    lines = []
    if result.skipped:
        lines.append(f"Skipped {result.skipped} with no example sentence.")
    if not result.finished:
        lines.append(
            f"Stopped after {result.answered + result.skipped} of {result.total}."
        )
    if result.answered == 0 and result.skipped:
        why = "Claude couldn't write any just now" if live else live_hint
        lines.append(f"Nothing to score: no word had a sentence ({why}).")
    else:
        lines.append(f"Score: {result.correct}/{result.answered}")
    if saver is not None and (moved := saver.summary()):
        lines.append(moved)
    return lines


@dataclass
class HskQuiz:
    """Everything one quiz needs, ready to play in any front end."""

    questions: list[Question]
    mode: Mode  # the mode as chosen (its skill, where its answer comes from)
    translating: bool  # whole sentences (the English, or producing: its pinyin)
    settings: GradeSettings
    judge: Judge | None  # Claude (word or gist rubric), or None when it's off
    sentences: SentencePart  # in the question, or (other word modes) after it
    saver: Saver | None  # None with save off

    @property
    def prepare(self) -> Callable[[Question], Question | None] | None:
        """The engine's `prepare` (translate modes: the word becomes its sentence)."""
        return self.sentences.translate if self.translating else None

    def session(
        self,
        judge: Judge | None = None,
        prepare: Callable[[Question], Question | None]
        | None
        | Literal[_Default.PREPARE] = _Default.PREPARE,
    ) -> QuizSession:
        """A fresh engine session; `judge` = the front end's (e.g. wrapped) judge,
        `prepare` = the front end's (e.g. wrapped to collect notes; default: ours)."""
        chosen = self.prepare if prepare is _Default.PREPARE else prepare
        return QuizSession(
            self.questions, settings=self.settings, judge=judge, prepare=chosen
        )


def _first_answer_only(judge: Judge) -> Judge:
    """The judge, shown only the bank's own pinyin: the other accepted spellings of a
    sentence (tone numbers, no tones, v for ü...) are noise to Claude."""

    def judged(question: Question, typed: str) -> Verdict:
        short = question.model_copy(
            update={"accepted_answers": question.accepted_answers[:1]}
        )
        return judge(short, typed)

    return judged


def build_quiz(
    options: QuizOptions,
    files: QuizFiles,
    *,
    judge_class: type[ClaudeJudge] = ClaudeJudge,
    before_asking: Callable[[], None] | None = None,
    before_writing: Callable[[], None] | None = None,
) -> HskQuiz:
    """Load the cards, deal the deck (a weighted draw, ADR 0017), and set up the judge, the
    sentence part and saving. Raises SetupError with the lines to show.

    `judge_class` is the judge to build (a fake in tests); `before_asking` /
    `before_writing` are called just before a slow Claude call (e.g. a spinner).
    """
    if problem := mode_problem(options.mode):
        raise SetupError(problem)
    if not files.cards.exists():
        hint = (  # the real file is made by the normalizer
            [f"Make it from {ROOT}: uv run python -m hsk_trainer.blocks.normalizer"]
            if files.cards == CARDS_FILE
            else []
        )
        raise SetupError(f"No cards file at {files.cards}.", *hint)

    wanted = HSK_MODES[options.mode]
    translating = wanted.answer_from == "sentence"
    from_bank = [f for f in wanted.show if f in SENTENCE_FIELDS]
    if translating and not from_bank:  # its answer comes from a sentence it must show
        raise SetupError(
            f"Mode {wanted.name!r} takes its answer from a sentence but shows none."
        )
    # The card has no sentence fields: they come from the bank as each word is shown.
    # A translate mode's deck is of word questions, turned into sentences one by one.
    on_card = [f for f in wanted.show if f not in from_bank] or ["hanzi"]
    shown = Mode(name=wanted.name, show=on_card, skill=wanted.skill)
    recalling = wanted.answer_from == "field"  # English -> pinyin (ADR 0016)
    producing = "sentence_english" in from_bank  # a whole sentence (ADR 0018)
    settings = SETTINGS
    if producing:
        settings = RECALL_SETTINGS
    elif translating:
        settings = TRANSLATE_SETTINGS
    elif recalling:
        settings = RECALL_SETTINGS
    saver: Saver | None = None
    try:
        all_cards = load_cards(files.cards)
        # Only this band's cards: a bad line in another band doesn't block this quiz.
        in_band = [c for c in all_cards if c.level == options.band]
        playable = with_answers(in_band, files.answers)
        if recalling:  # a word from any band can fit the same English
            try:
                everyone = with_answers(all_cards, files.answers)
            except (ValidationError, ValueError):  # a bad line in another band
                everyone = playable  # mustn't block this band: its own words only
            playable = recall_cards(playable, everyone)
        store: ProgressStore | None = None
        weights = None
        if options.save and files.progress.exists():  # skewed to misses (ADR 0020)
            store = ProgressStore(files.progress)  # (a first quiz makes the file)
            weights = miss_weights(store.boxes(wanted.skill))
        questions = build_deck(
            playable,
            shown,
            options.n,
            levels=[options.band],
            seed=options.seed,
            weights=weights,
        )
        # The bank knows every card, so other bands' lines stay as they are.
        bank = SentenceBank(
            all_cards,
            path=files.sentences,
            seen_path=files.seen,
            removed_path=files.removed,
        )
        live = LiveSentences(
            bank, all_cards, enabled=options.live, before_waiting=before_writing
        )
        by_id = {c.id: c for c in playable}
        sentences = SentencePart(live, from_bank, questions, by_id)
        # Up-front data check (a card nobody can answer), kept apart from the quiz so
        # a ValueError mid-quiz is never mislabelled as a bad file.
        QuizSession(questions, settings=SETTINGS)
        if options.save:  # only now: a quiz that can't start leaves no new file behind
            saver = Saver(store or ProgressStore(files.progress), wanted.skill)
    except ProgressFileError as err:  # your progress file (a ValueError too)
        raise SetupError(
            f"Can't use your progress file {files.progress}:",
            str(err),
            "Nothing was changed. To practise anyway: add --no-save.",
        ) from err
    except RemovedListError as err:  # the removed list (a SentenceFileError)
        raise SetupError(
            f"Can't read the removed-sentences list {files.removed}:",
            str(err),
            "Restore it with git checkout, or fix it.",
        ) from err
    except SentenceFileError as err:  # the bank (a ValueError: caught first)
        raise SetupError(
            f"Can't read the sentence bank {files.sentences}:",
            str(err),
            "Restore it with git checkout, or fix the line it names.",
        ) from err
    except (ValidationError, ValueError) as err:  # bad or partial data file
        hint = []
        if files.answers == ANSWERS_FILE and isinstance(err, AnswerFileError):
            hint = [  # the real file is committed, so this is a broken checkout
                "Restore it with git checkout, or fix it with:",
                "uv run python -m hsk_trainer.blocks.answer_writer",
            ]
        raise SetupError(
            f"Can't build a quiz from {files.cards} and {files.answers.name}:",
            str(err),
            *hint,
        ) from err
    except OSError as err:  # a data file that can't be opened
        raise SetupError(f"Can't read the quiz files: {err}") from err

    judge: Judge | None = None
    if options.judge and producing:
        judge = _first_answer_only(
            judge_class(
                SENTENCE_PINYIN_SUBJECT,
                cache_file=files.judge_cache,
                before_asking=before_asking,
                rubric=SENTENCE_PINYIN_RUBRIC,
                max_chars=SENTENCE_PINYIN_MAX_CHARS,
            )
        )
    elif options.judge and translating:
        judge = judge_class(
            TRANSLATE_SUBJECT,
            cache_file=files.judge_cache,
            before_asking=before_asking,
            rubric=GIST_RUBRIC,
            max_chars=GIST_MAX_CHARS,
        )
    elif options.judge and not recalling:  # pinyin: code can check it, no judge
        judge = judge_class(
            JUDGE_SUBJECT, cache_file=files.judge_cache, before_asking=before_asking
        )
    return HskQuiz(
        questions=questions,
        mode=wanted,
        translating=translating,
        settings=settings,
        judge=judge,
        sentences=sentences,
        saver=saver,
    )


# -- stats: the numbers `hsk stats` prints and the web Stats page shows ---------------


def skills() -> dict[str, list[str]]:
    """Each skill and the modes that practise it, in mode order (from config)."""
    found: dict[str, list[str]] = {}
    for m in HSK_MODES.values():
        found.setdefault(m.skill, []).append(m.name)
    return found


@dataclass
class SkillReport:
    """One skill's numbers in one band."""

    skill: str
    modes: list[str]
    stats: SkillStats


@dataclass
class BandStats:
    """One band: its size, a label per word (hanzi + pinyin), and each skill."""

    band: int
    words: int
    label: dict[str, str]
    skills: list[SkillReport]


def nothing_yet(s: SkillStats) -> bool:
    """No answer saved for this skill yet (every word new, nothing in the last week)."""
    return s.new == s.cards and not (s.recent_answered or s.recent_unchecked)


def box_counts(s: SkillStats) -> list[tuple[int, int]]:
    """(box, words in it) for every box of the rule, and any box past its last."""
    last = max([len(RULE.waits), *s.by_box])
    return [(b, s.by_box.get(b, 0)) for b in range(1, last + 1)]


def week_pct(s: SkillStats) -> int | None:
    """The last 7 days' accuracy in %, rounded down (199/200 = 99%); None = no
    checked answers."""
    if not s.recent_answered:
        return None
    return 100 * s.recent_right // s.recent_answered


def week_line(s: SkillStats) -> str:
    """The last 7 days: "41/50 right (82%)", plus answers nobody could check."""
    if s.recent_answered:
        week = f"{s.recent_right}/{s.recent_answered} right ({week_pct(s)}%)"
    else:
        week = "no checked answers"
    if s.recent_unchecked:
        week += f" (+{s.recent_unchecked} not checked)"
    return week


def has_progress(path: Path) -> bool:
    """Is there saved progress to show? A missing or empty file means no: the stats
    never make (or set up) the file just to look at it; the first quiz that saves does."""
    return path.exists() and not (path.is_file() and path.stat().st_size == 0)


def gather_stats(
    files: QuizFiles, band: int | None = None, now: datetime | None = None
) -> list[BandStats] | None:
    """Per band (one, or all in the cards file) and skill: the progress numbers from
    `skill_stats`. None if no progress is saved yet. Changes nothing. Raises SetupError
    (ready-to-show lines) if the cards or progress file can't be read."""
    if not has_progress(files.progress):
        return None
    try:
        all_cards = load_cards(files.cards)
    except (ValidationError, ValueError, OSError) as err:
        raise SetupError(f"Can't read the cards file {files.cards}:", str(err)) from err
    now = now or datetime.now(UTC)
    if now.utcoffset() is None:  # before the try: not the progress file's fault
        raise ValueError("now needs a timezone (e.g. datetime.now(UTC))")
    levels = sorted({c.level for c in all_cards})
    if band is not None and band not in levels:
        raise SetupError(
            f"No band {band} in the cards file {files.cards}.",
            f"Bands there: {', '.join(map(str, levels))}.",
        )
    bands = [band] if band is not None else levels
    found = skills()
    out: list[BandStats] = []
    try:
        store = ProgressStore(files.progress)
        for b in bands:
            in_band = [c for c in all_cards if c.level == b]
            # hanzi + pinyin: two readings of one character (还 hái / huán) differ
            label = {
                c.id: " ".join(
                    filter(None, [c.fields.get("hanzi", c.id), c.fields.get("pinyin")])
                )
                for c in in_band
            }
            reports = [
                SkillReport(skill, modes, skill_stats(store, label, skill, now))
                for skill, modes in found.items()
            ]
            out.append(BandStats(b, len(in_band), label, reports))
    except (ProgressFileError, OSError) as err:  # only the file's problems
        raise SetupError(
            f"Can't read your progress file {files.progress}:", str(err)
        ) from err
    return out
