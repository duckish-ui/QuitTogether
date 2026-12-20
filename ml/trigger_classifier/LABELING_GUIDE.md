# Trigger labeling guide

Pick the **one** trigger that best explains *why the craving happened in that
moment*. Same six labels as the app and the Gemini prompt
([`prompt.txt`](prompt.txt)).

| Label | Use when the note points to… | Examples |
|---|---|---|
| `stress` | work, school, money, conflict, anxiety, bad news, feeling overwhelmed | "fight with my boss and I almost caved" |
| `social` | being around people who smoke or vape, parties, peer pressure, a friend offering one | "my cousin lit up next to me at the bbq" |
| `alcohol` | drinking, bars, being drunk or buzzed | "two beers in and the urge hit hard" |
| `boredom` | nothing to do, waiting, idle time, restlessness | "long drive and nothing to do but crave" |
| `after_meals` | right after eating, or coffee with or after food | "after dinner is the worst" |
| `other` | a clear craving but none of the above (smells, ads, habit cues, waking up, no reason given) | "smelled smoke walking past a bar's patio" |
| `skip` (key `s`) | not about a craving, can't tell what happened, or only celebrates a milestone | "Day 30! Feeling great" |

## Tie-break rules

1. **Drinking beats social.** At a party *and* drinking → `alcohol`. Alcohol
   is the stronger, better-studied trigger, and the rule keeps labels consistent.
2. **Emotion beats setting.** Stressed at a party, not drinking → `stress` only
   if the note says the stress caused the craving; otherwise `social`.
3. **The cause, not the outcome.** "I slipped" says nothing about the trigger;
   label from the reason given. No reason → `other`, or `skip` if it's unclear
   the person even had a craving.
4. **Don't guess from the subreddit or your own experience.** Label only from
   the words in the note (the source link is there if a sentence is ambiguous).

## Why the rules matter

F1 compares Gemini to *you*. If you label the same situation differently on
different days, the score measures your inconsistency, not the model. If
there's time, relabel 20 random notes a few days later and count how many you
change. That's your own agreement rate, a useful ceiling to quote next to the
model's F1.

## What to report

From `classify.py score`: macro F1 and per-trigger F1, with the number of
notes per trigger. Say what it was measured on, e.g. "macro F1 0.xx on 104
hand-labeled public forum posts (r/stopsmoking, r/QuitVaping)".
