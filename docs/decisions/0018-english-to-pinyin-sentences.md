# 0018: English → pinyin for whole sentences

- **Status:** Accepted (2026-12-10)
- **In plain words:** A new mode, `english_pinyin_sentence`: you see the English of a bank sentence and type the whole sentence in pinyin. Tones are optional (all or none), but a tone you type must be right. If your answer isn't the bank's version, the Claude judge decides whether it's another correct way to say it; with the judge off, you mark yourself.

## Context
- The user, after playing: "we also need English to pinyin sentences; right now we only have words" (ADR 0016 added English → pinyin for words only).
- Producing a sentence is harder than translating one (ADR 0012), and the same English can be said several right ways in Mandarin (我爸爸是医生 / 我的爸爸是医生).

## Decision
1. **A mode as config:** `english_pinyin_sentence` shows the new bank field `sentence_english`, takes its answer from the sentence (`answer_from="sentence"`, like `translate`) and has its own skill, `sentence_recall`, with its own boxes. The deck is still of words (ADR 0017's weighted draw); each word's sentence becomes the question.
2. **Code checks first:** `recall.sentence_forms` lists the accepted ways to type the bank's pinyin: tone marks, tone numbers (neutral bare or 5), no tones, ü as v, and the spoken tones where speech really changes them: 不 → bú before a 4th tone, 一 → yí before a 4th tone and yì before tones 1–3 (but yī last, after 第 and in numbers and dates), 个 → neutral ge (only when the characters line up one per syllable, so each syllable's character is known). The generic grader compares, without typo forgiveness (one letter is another syllable).
3. **Tones all or nothing for the code check:** listing every mix (tones on some syllables) would run to millions of spellings for a 15-syllable sentence. A half-toned answer goes to the judge, or to your own mark.
4. **The judge for everything else:** a Mandarin-specific rubric (`SENTENCE_PINYIN_RUBRIC` in `quiz_setup.py`): accept another correct, natural sentence with the same meaning; reject a wrong typed tone, a meaning change or ungrammatical Mandarin; unsure means wrong. It is shown only the bank's own pinyin, not the 30 spellings.
5. **After the answer:** the characters, the pinyin and the word the sentence was for. Your own mark asks "Did you say it right?".

## Why / alternatives considered
- **Code check only:** unfair. A different correct sentence would be marked wrong, and the question can't say which wording it wants.
- **Judge only:** slow and costs a call for every answer, though most right answers match the bank exactly.
- **Type characters instead of pinyin:** needs a Chinese keyboard; pinyin is what the user asked for.

## Consequences
- ✅ The sentence bank now trains production, not only recognition.
- ⚠️ A half-toned but correct answer waits for the judge (or your own mark).
- ⚠️ The judge can be wrong on a borderline sentence; there is no eval set for this rubric yet (FUTURE.md).
