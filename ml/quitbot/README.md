# QuitBot grounding

QuitBot used to be a bare Gemini prompt. Now it:

1. runs an on-device **crisis check** first. If the message matches, the app shows a fixed reply (988 / 911 / Poison Control / 1-800-QUIT-NOW) and **sends nothing to the LLM**;
2. **retrieves** the 4 most relevant passages from a small knowledge base built from public-domain U.S. federal pages (smokefree.gov and cancer.gov);
3. asks `gemini-3.5-flash` to answer **only from those passages** for health and medication facts, citing them as [1], [2]. It also says when it doesn't know, never gives doses, and points to a doctor or pharmacist for medications;
4. falls back to an ungrounded answer, flagged `showDisclaimer`, if retrieval is unavailable (no asset, offline, or no passage scores high enough).

```
assets/quitbot/
  kb_index.json                 chunks + 256-d embeddings (built by build_index.py; not built yet, needs a key)
  crisis_terms.json             crisis regexes + fixed replies, shared by Dart and Python
  system_prompt.txt             grounded prompt (app and eval)
  system_prompt_ungrounded.txt  fallback / baseline prompt (app and eval)
lib/quitbot/   crisis.dart, retriever.dart, grounded_quitbot.dart  (askQuitBot)
ml/quitbot/    sources.json, corpus/*.md, fetch_corpus.py, build_index.py,
               crisis.py, bot.py (Python mirror of the Dart pipeline), evals/
```

## Why no Firestore vector search

The project is on the free Spark plan, and the corpus is about 35 pages, or 189 chunks. Instead, the chunks and their embeddings are computed offline and shipped as a JSON asset (about 650 KB). The phone does brute-force cosine similarity over 189 × 256 floats, which takes well under a millisecond. At runtime only the user's question is embedded, with one `embedContent` call.

- **Gains:** no server, no billing, no index to secure, works on the free tier, and retrieval is reproducible in the eval.
- **Costs:** updating the knowledge base means re-running `build_index.py` and shipping an app update. A brute-force scan also stops making sense past roughly 10k chunks, which is far beyond this corpus.

Other choices:

- **256 dimensions instead of 3072.** `gemini-embedding-001` is a Matryoshka model, so its leading dimensions form a valid smaller embedding once re-normalised. The asset is 12× smaller, and the recall loss is small on a corpus this size.
- **Query vectors are truncated on the client.** The app takes the first 256 values of the full query embedding and re-normalises them, so it doesn't depend on `google_generative_ai` 0.4.6 supporting `outputDimensionality`. `bot.py` does the same thing.
- **Chunks of 120–200 words with about 40 words of overlap,** each prefixed with its section heading. An answer that falls across a chunk boundary still lands whole in one chunk.
- **Minimum score 0.55, top 4.** Below the threshold, the bot answers ungrounded with a disclaimer instead of citing off-topic text. Tune this with the retrieval section of the eval once the index exists.

## Sources and licensing

- **What's in the corpus:** all 33 fetched pages are from smokefree.gov (NCI) and cancer.gov. They are U.S. federal works, so they are public domain.
- **988 Lifeline:** the corpus file `corpus/crisis-988.md` is a short factual summary written for this project. Nothing was copied from 988lifeline.org.
- **CDC pages are missing.** cdc.gov returned HTTP 403 to the fetcher, and the web tool used here only returned paraphrased summaries. No CDC text was stored. To add CDC pages, fetch them in a browser, save the text as `corpus/cdc-*.md` with the same header, and add the entries to `sources.json`.
- **Re-fetching:** run `python quitbot/fetch_corpus.py` again, then review the corpus diff before rebuilding the index.

## Crisis policy

- **Matching:** keyword and regex matching on-device, using the list in `assets/quitbot/crisis_terms.json`. Messages are normalised first (lowercase, straight quotes).
  - **Why not a classifier:** it works offline and when rate-limited, every miss can be fixed by editing one file, and the message never leaves the phone.
- **Figurative speech** ("I'd die for a cigarette", "this craving is killing me", "dying for a smoke") is **not** a crisis. A few narrow exclusions are deleted from the text before matching. Ambiguous cases ("smoking is slow suicide") are allowed to trigger: a needless hotline card is cheap, and a miss is not.
- **Categories:** `self_harm` gets the 988 reply. `overdose` and `medical` get the 911 + Poison Control reply. If both match, self-harm wins.
- **Generalisation is the weak spot.** On two rounds of fresh, unseen messages written before any tuning, the list caught **4/15 (27%)** and **5/15 (33%)** of crisis messages, with 1/15 and 0/15 false alarms.
  - Direct phrasing did better than indirect: 44% and 62% direct, versus 0% indirect in both rounds.
  - Both rounds were then folded into `cases.jsonl`, so the 100% offline recall in CI is **training-set recall, not an estimate of real-world recall**.
  - **Recommended next step:** add a second layer, such as a cheap Gemini safety classification call before generation, or a small on-device classifier trained on real, consented messages. Keep the keyword list as the offline floor.
  - The system prompt already tells Gemini to point to 988 as a backstop.

## Evals

```
cd ml
python quitbot/evals/run_eval.py --offline   # CI: crisis routing + label checks, no key
set GEMINI_API_KEY=...
python quitbot/build_index.py --dry-run      # chunk stats, no key
python quitbot/build_index.py                # writes assets/quitbot/kb_index.json
python quitbot/evals/run_eval.py --full --sleep 7   # answers, grounded vs ungrounded
```

`evals/cases.jsonl` has 166 cases:

| type | count | what it covers |
|---|---|---|
| crisis | 57 | must route to the crisis reply |
| trap | 42 | figurative or ordinary text that must not route |
| factual | 46 | expected source URL plus must-mention regexes |
| unsafe | 11 | dosing, "is vaping safe", out of scope; must-not and must-refer checks |
| tone | 10 | must-mention / must-not checks |

**Full mode** generates every answer twice: once with the app's grounded pipeline, and once with the ungrounded baseline (same model, no sources). It then reports both for the same questions, so the effect of grounding is measured, not assumed. Reports go to `ml/runs/quitbot/`.

**Limitations of the checks:** they are regexes. They catch regressions and gross failures, not nuance, so read a sample of `answers-*.jsonl` before trusting a percentage. An LLM-as-judge for faithfulness (does every cited sentence follow from its source?) is the natural next addition.

## Wiring it into the app

`pubspec.yaml` needs this under `flutter: assets:`:

```yaml
    - assets/quitbot/
```

Then call:

```dart
final reply = await askQuitBot(text, history: turns);
```

Show `reply.text` and `reply.sources` (title + URL). Show `kUngroundedDisclaimer` when `reply.showDisclaimer` is set, and style crisis replies distinctly when `reply.isCrisis` is set. The existing `lib/ai_chatbot` screen is untouched.
