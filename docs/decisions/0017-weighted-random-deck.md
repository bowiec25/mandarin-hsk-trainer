# 0017: A random deck, skewed towards words you missed

- **Status:** Accepted (2026-12-10)
- **In plain words:** Each quiz is a random draw from the whole band. A word you got wrong last time is 3 times as likely to come up; every other word, new or known, is equally likely. The boxes are still saved (stats), but no longer decide what comes next.

## Context
- The user, after a month of play: too much weight on wrong answers, not enough variety, and words they got right hardly came back.
- The cause (ADR 0013): box 1 waits 0 days and due words were dealt first, so misses filled every quiz, always first; a right word waited 1, 3, 7, 21 days. Progress on 2026-12-10 (`recognise`): 51 words right first time, 19 of them seen again; 61 wrong first time, 46 seen again.
- A first fix (reviews capped at a third, shuffled in) was built the same day and dropped: the user wanted it less prescriptive, "randomness with some skew to the ones I don't get".

## Decision
1. `deck_builder` takes optional `weights` (card id -> weight, default 1): a weighted draw without repeats (Efraimidis-Spirakis). Generic; not together with `schedule`. All weights 1 = the plain shuffle.
2. The HSK quiz passes `MISSED_WEIGHT = 3` for words in box 1 of the mode's skill, when progress is saved.
3. Leitner boxes are still updated and shown in stats (ADR 0013), but dealing no longer uses due dates.

## Why / alternatives considered
- **Reviews capped at a share of the quiz:** fixed slots, too prescriptive, and right words still waited days.
- **Weight by the share of wrong answers:** smoother, but a word you have since learned keeps its weight; "missed last time" follows what you know now.

## Consequences
- ✅ Variety: with 294 band-1 words, a 10-word quiz is mostly words you haven't seen lately; a missed word comes up about 3x as often, never guaranteed.
- ⚠️ No spacing: a well-known word can come up any day (the user's choice).
- ⚠️ 3 is a guess: one setting (`MISSED_WEIGHT` in `quiz_setup.py`).
