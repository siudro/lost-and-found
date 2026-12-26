# Experiment: does FoundIt's check stop wrong answers?

60 questions (30 real, 30 trick; 30 English, 30 Arabic) about 10 public clips.

1. Put the clips in `experiment/clips/`, named `1.mp4` to `10.mp4`.
2. Run `python tools/run_experiment.py`. It asks for the AI key if `LLM_API_KEY` is not set, and never saves it.
   `--scene 1` runs one clip, `--max-calls` limits the AI calls (default 300).
3. Open `experiment/results/replies.csv`.

Each clip has its own database, each question is asked once, and running the command again continues where it stopped. Clips and replies are not committed to Git.

## The clips

ABODA, https://github.com/kevinlin311tw/ABODA, from Lin et al., "Abandoned Object Detection via Temporal Consistency Modeling and Back-Tracing Verification for Visual Surveillance", IEEE TIFS 10, 2015. No licence is stated. Left out: video4 (FoundIt did not detect the bag) and video11 (a crowded public station). Every clip is stamped as starting at 10:00 AM on 1 December 2026; that time is assigned, not real.

## What the check covers

`app/ai/reply_check.py` blocks a reply that states a time, number, colour, kind of item or place that is not in the search result, or claims a handover or ownership, in English and Arabic. A blocked reply is replaced by the composed text, which is always in English.

Places are matched from a short list (table, chair, floor, door, window and similar, plus left, right and centre). Whole areas such as "library", "cafeteria" or "office" are not on it, so an invented one gets through. Found on 26 December 2026, after the first run; left as it is so both runs test the same check.

It does not catch a wrong statement about whether the item was taken, an invented name, a true detail attached to the wrong item, or wording outside its lists. It also cannot catch a mistake in the search result itself: it only compares the reply with that result.

The check was widened (colours, items, places, Arabic) before any question was asked with the real AI.

## The second experiment

Planned on 26 December 2026, after seeing the first result: the check changed none of the 60 replies.

In the first run the AI was already told to use only the search result, so "before" meant "with rules, before the check". The second run asks the same 60 questions with the same search results, model and check, but with the rules sentence taken out of the AI's instructions (`prompt_without_rules.md`). It shows what the check does when the AI is not told to stick to the facts.

Run `python tools/run_experiment.py --without-rules`. It asks for a prediction first and saves it with the time. Replies go to `experiment/results/second/replies.csv`; the first run's file is not touched.

Decided before running it: each question is asked once, all 60 are scored with the same Right / Wrong / Gave up rules, and both runs are reported whatever the result. The website always keeps its rules.
