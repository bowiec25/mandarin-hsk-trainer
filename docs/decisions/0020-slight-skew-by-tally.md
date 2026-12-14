# 0020: A slight skew to words you miss more than you get right

- **Status:** Accepted (2026-12-14). Replaces the weight rule of ADR 0017 (a word in box 1 is 3x as likely); the random draw from the whole band stays.
- **In plain words:** the deck is still a random draw, but a word you've missed more often than you've got right is a little likelier: 1.25x after one net miss, at most 1.5x. Get it right and the boost shrinks; once your rights catch up with your misses it's gone.

## Context
- ADR 0017 gave a word you missed last time 3x the weight, and one right answer took it all away.
- The user, comparing with the longevity trainer (1 + 0.25 per net miss, at most 2x): "I prefer the longevity trainer one but please cap it at like 0.5x". Read as: the extra stops at +0.5, so at most 1.5x. The longevity trainer gets the same cap (its ADR 0021).

## Decision
`quiz_setup.miss_weights(boxes)`: weight = min(1.5, 1 + 0.25 x (wrong - right)) for each word with more misses than rights in this skill; every other word is weight 1. `MISS_STEP` and `MAX_WEIGHT` are settings in `quiz_setup.py`. Uses the right and wrong counts the progress store already keeps; no new data.

## Options not taken
- Keep 3x on the last answer: the user found it the less fair of the two.
- Uncapped tally: one stubborn word could crowd out the rest.

## Consequences
Gentler and steadier: a word you keep missing comes back somewhat more often, not three times as often, and one lucky right answer doesn't erase a long run of misses.
