# 0019: Tones never make a pinyin answer wrong

- **Status:** Accepted (2026-12-11). Replaces the tone rules of ADR 0016 ("a tone you type must be right") and ADR 0018 ("tones all or none; a half-toned answer goes to the judge").
- **In plain words:** in the two pinyin modes, tones don't count at all. Right tones, wrong tones, some tones or none: if the letters are right, the answer is right. The right tones are still shown after every answer, so you keep seeing them.

## Context
- ADR 0018 left a judgement call open: a sentence typed with tones on only some syllables couldn't be listed (every mix runs to millions), so it went to the Claude judge or your own mark.
- The user, 2026-12-11: "I don't care about tones, don't want to be wrong on tones". Their aim is the words and sentences, not tone accuracy.

## Decision
1. **The generic grader gets a `fold` setting:** a function run on the typed answer and every accepted answer before comparing. The grader stays generic: it doesn't know what is dropped (another quiz could drop French accents the same way).
2. **HSK passes `recall.toneless`** in `RECALL_SETTINGS` (both pinyin modes): it drops tone marks and tone numbers and keeps the dots of ü, so 绿 lǜ still isn't typed "lu".
3. **The sentence judge's rubric** now says tones never count, so a different wording with wrong tones isn't rejected for its tones.
4. **Kept:** the lists of tone forms in `recall.py` (harmless, and they still give the spellings shown). The 一 / 不 spoken-tone logic is no longer needed for marking, but stays: it documents what speech does and is tested.
5. **Also decided the same day:** 二 and 两 count for each other in English → pinyin (`recall.SAME_MEANING`). They share only one shown meaning ("two"), so the two-meanings synonym rule from ADR 0016 missed them; the rule itself stays.

## Options not taken
- **Tones optional but right when typed (the old rule):** the user doesn't want to be marked wrong on tones.
- **Mark wrong tones as "right, but check the tones" (like a typo):** gentler, but still a flag the user said they don't want.

## Consequences
- Easier: no judge call for half-toned sentences; fewer "wrong" marks that were only tones.
- Cost: the quiz no longer trains tones. Homophones apart from tone (mǎi 买 / mài 卖) both count for either; the English shown makes the intended word clear.
