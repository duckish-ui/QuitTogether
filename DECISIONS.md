# Architecture decisions

One entry per decision, for "why did you choose X?" questions in interviews.
Each entry has five parts: **Decision / Options considered / Why / Cost (what
you gave up) / At 10x scale**.

How to use this: read the decision and options, then **say your own Why, Cost
and 10x answers out loud before opening the notes.** Then rewrite the
"Your words" lines in your own voice. An interviewer will push on whatever
you write, so it should be what you'd actually say.

---

## 1. Score relapse risk on the phone (TFLite), not on a server

**Decision:** Run the risk model on the device with `tflite_flutter`.

**Options considered:** (a) on-device TFLite; (b) a Cloud Function or Cloud
Run endpoint that scores each check-in; (c) a hand-written rule
("nudge every evening").

> Think first: what does a server endpoint cost a Spark-plan app? What
> happens when the user is offline at 11 pm with a craving? What can't the
> phone do that a server can?

<details><summary>Notes</summary>

* **Why:** Works offline at the moment a craving hits. Check-in data never
  has to leave the phone just to be scored. No server to pay for or keep up
  (Cloud Functions need the paid Blaze plan). The model is 1.3 KB, so it adds
  nothing to the app's size.
* **Cost:** A new model ships only with an app update (or you'd have to
  build remote model download). It's harder to log what the model predicted
  for monitoring. Features must be computed identically in Dart and Python,
  so there's a parity test (`test/ml/` + `ml/tests/test_parity_fixture.py`).
* **At 10x:** Still on-device for scoring. Add Firebase ML model hosting to
  update the model without a store release. Log (consented) predictions next
  to outcomes to watch for drift. If the model grows past what logistic
  regression can do, distill it into a small MLP that still fits in TFLite.
</details>

**Your words:** …

---

## 2. Label triggers with Gemini instead of training a classifier

**Decision:** Gemini (`gemini-3.5-flash-lite`, one fixed prompt) maps free-text
notes to six triggers, validated against hand labels with per-trigger F1.

**Options considered:** (a) prompt an LLM; (b) train a text classifier
(TF-IDF + logistic regression, or a fine-tuned small transformer); (c) make
users pick a trigger chip and skip the notes.

> Think first: how many labeled notes would (b) need per class? How many do
> you have? What does each option cost per note, and what leaves the phone?

<details><summary>Notes</summary>

* **Why:** No labeled training set exists, and a trained classifier would
  need hundreds of labels per class. An LLM needs zero training labels, so
  the ~100 hand labels go to *measuring* it instead. The chips (c) are kept:
  when the user picks one, Gemini isn't called at all.
* **Cost:** Per-call latency and API cost. Notes leave the device (only with
  consent). The output depends on a model version you don't control, so a
  Gemini update can change F1: re-run the eval when the model changes.
* **At 10x:** Use Gemini labels plus the user's own chip choices as training
  data, train a small on-device classifier, and keep Gemini as the fallback
  for low-confidence notes. That cuts cost and keeps more notes on the phone.
</details>

**Your words:** …

---

## 3. Ship logistic regression; use gradient boosting as the check

**Decision:** Train both, ship logistic regression.

**Options considered:** (a) logistic regression; (b) gradient boosting
(`HistGradientBoostingClassifier`); (c) a neural net.

> Think first: what does each one need to run inside TFLite? With tens of
> users, which overfits? What does it mean if boosting barely beats logistic?

<details><summary>Notes</summary>

* **Why:** Logistic regression is `sigmoid(w·x + b)`, which is exactly one
  dense layer in TFLite, and the export asserts the phone's output matches
  scikit-learn to 1e-5. It's hard to overfit on small data, and its weights
  explain themselves ("alcohol raises risk"). Boosting is there to show
  whether non-linear structure is being left on the table: if its AUC
  interval overlaps logistic's, the simple model wins.
* **Cost:** It can't learn interactions (alcohol *and* evening) unless you
  hand-build them as features.
* **At 10x:** With much more data, if boosting wins by a margin beyond the
  bootstrap interval, distill it into a small MLP for TFLite. Trees don't
  convert cleanly.
</details>

**Your words:** …

---

## 4. Split train and test by time, not at random

**Decision:** Train on the earliest 75% of the timeline, test on the rest,
and drop training rows whose 24-hour label window crosses the cutoff.

**Options considered:** (a) random row split; (b) split by user; (c) time
split with purging.

> Think first: in a random split, can a training row's label "see" a test
> row? Two check-ins from the same evening, one in train and one in test:
> what does the model learn? How will the model actually be used?

<details><summary>Notes</summary>

* **Why:** The model is used to predict the future, so it's tested on the
  future. A random split puts neighboring check-ins (often before the same
  slip) on both sides, so the model memorizes the slip and AUC looks
  inflated. Purging stops training labels from peeking past the cutoff.
* **Cost:** Fewer training rows, and the test period may differ (holidays,
  new users), so test AUC is noisier. Confidence intervals resample whole
  users to show that noise honestly.
* **At 10x:** Use rolling-origin evaluation (several cutoffs) to watch for
  drift over time, plus a per-user split to check it works on brand-new
  users (cold start).
</details>

**Your words:** …

---

## 5. QuitBot retrieval: an on-device index, not Firestore vector search or a vector DB

**Decision:** Embed the vetted corpus (CDC, NIH/NCI, smokefree.gov) offline
into a JSON asset, and run cosine similarity on the phone. Only the user's
question is embedded at runtime.

**Options considered:** (a) Firestore vector search; (b) a dedicated vector
database (Pinecone, pgvector); (c) on-device index in an asset.

> Think first: how many chunks is the corpus? How often does it change? What
> does (a) or (b) need that a Spark-plan Flutter app doesn't have?

<details><summary>Notes</summary>

* **Why:** The corpus is a few hundred chunks that change a few times a year.
  Brute-force cosine over a few hundred 256-dimension vectors is instant on a
  phone. No server, no Blaze plan, no vector index to manage, and retrieval
  works with flaky signal. The originally planned Firestore vector search
  needs server-side queries and the paid plan for this app's setup.
* **Cost:** Updating the corpus means shipping an app update (or downloading
  a new index file). It doesn't scale to large or per-user corpora. The
  query embedding still needs the network.
* **At 10x:** If the corpus grows to thousands of documents or becomes
  per-user (personalized), move to Firestore vector search or pgvector behind
  an endpoint, which also allows updating sources without a release.
</details>

**Your words:** …

---

## 6. Synthetic data tests the code; it never produces results

**Decision:** Keep a synthetic generator (300 users) for pipeline tests and
demos, stamp its output `SYNTHETIC`, and block it from shipping.

**Options considered:** (a) train and report on synthetic data; (b) no
synthetic data at all; (c) synthetic data for tests only.

> Think first: if you write the generator's rules, what is the model's AUC
> actually measuring? What do you say when an interviewer asks "on what
> data?"

<details><summary>Notes</summary>

* **Why:** A model trained on the generator rediscovers the generator's own
  rules, so its AUC measures the code, not the idea. It's still worth having:
  it makes every step runnable before real data exists.
* **Cost:** No headline number until real users log for a few weeks.
* **At 10x:** Same rule. Synthetic data for load tests and edge cases, real
  data for claims.
</details>

**Your words:** …

---

## 7. Crisis detection: a rule list on the phone, before the LLM

**Decision:** Every QuitBot message is first checked against a shared list of
crisis patterns (`assets/quitbot/crisis_terms.json`, read by both Dart and the
Python eval). A match returns a fixed reply pointing to 988, 911 and Poison
Control, and the message is never sent to Gemini.

**Options considered:** (a) keyword/regex list; (b) ask Gemini to judge
safety; (c) a trained on-device classifier; (d) rely on Gemini's own safety
filters.

> Think first: which failure is worse here, a missed crisis or a false alarm?
> What happens to option (b) when the network is down? How would you *know*
> how good the list is?

<details><summary>Notes</summary>

* **Why:** Deterministic, instant, works offline, and the safety path doesn't
  depend on a model you don't control. Figurative phrases ("I'd die for a
  cigarette") are excluded narrowly so the bot stays usable.
* **Cost, measured honestly:** 57/57 recall on the cases the list was tuned
  on, but only about 30% (4/15 and 5/15) on two rounds of new phrasings
  written and scored *before* tuning. Indirect phrasing ("everyone would be
  better off without me") was missed in both rounds. A rule list overfits to
  the phrasings you thought of. That gap between tuned and held-out numbers
  is the real result, and a good story about evaluation.
* **At 10x:** Keep the rules as a fast first layer and add a second one: a
  small on-device text classifier or a Gemini safety check, with a held-out
  test set that's never used for tuning, and recall as the metric that must
  not drop.
</details>

**Your words:** …
