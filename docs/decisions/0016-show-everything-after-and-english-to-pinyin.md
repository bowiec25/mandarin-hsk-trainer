# 0016: Show the whole word after every answer, and an English → pinyin mode

- **Status:** Accepted (2026-12-09)
- **In plain words:** After any word answer, right or wrong, you see the pinyin and the word in a sentence, even in `char` mode. And a new mode, `english_pinyin`, asks the other way round: see the English, type the pinyin.

## Context
- The user, after playing: in `char` mode, when you don't know the character, the answer taught you only the English. They also asked for a game from English to pinyin.

## Decision
1. **After a word answer, show whatever the question hid:** hanzi, pinyin, a sentence, its pinyin and its English. The sentence comes from `live_sentences` (ADR 0011), started while you answer. No sentence = a note, and the quiz goes on.
2. **`english_pinyin`** shows up to 4 meanings, leaving out any that give the pinyin away ("mama"). It is its own skill, `recall`, with its own boxes: producing a word is harder than recognising it.
3. **Tones are optional, but a tone you type must be right.** `gaoxing`, `gao1xing4` and `gāo xìng` all count; `ü` can be typed `v`. No typo forgiveness (one letter is another syllable).
4. **No judge:** code can check pinyin (ADR 0002). `recall.py` lists the accepted spellings and the generic grader compares.
5. **A word that fits the same English counts** (happy: 高兴 or 开心): at least two shown meanings in common, from any band (the same first meaning alone let 次 pass for 时候, both "time"; tightened after code review). A bad answers line in another band only drops the synonyms from that band. The result then says which word was asked.

## Why / alternatives considered
- **Tones required:** slower to type, and it fails people who know the word. The right tones are always shown after.
- **Marking a synonym wrong:** unfair, as the question can't tell them apart. The cost: the asked word's box moves up though you recalled another.
- **Any listed reading counts** (听 tīng / yǐn): simple; the usual one is shown first.

## Consequences
- ✅ Every word question now teaches the character, the sound and a use.
- ⚠️ The character-only modes now use Claude for new sentences too (`--no-live` or the page's switch turns it off), and a very quick answer can wait for its sentence.
- ⚠️ A broken sentence bank now stops every word mode with a clear message, not only the sentence modes.
