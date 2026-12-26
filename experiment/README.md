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

The runs and the first lie test used version 1 of the check, kept in `followup/reply_check_v1.py`. It blocks a reply that states a time, number, colour, kind of item or place that is not in the search result, or claims a handover or ownership, in English and Arabic. A blocked reply is replaced by the composed text, which is always in English.

Places are matched from a short list (table, chair, floor, door, window and similar, plus left, right and centre). Whole areas such as "library", "cafeteria" or "office" are not on it, so an invented one gets through. Found on 26 December 2026, after the first run; left as it is so both runs test the same check.

It does not catch a wrong statement about whether the item was taken, an invented name, a true detail attached to the wrong item, or wording outside its lists. It also cannot catch a mistake in the search result itself: it only compares the reply with that result.

The check was widened (colours, items, places, Arabic) before any question was asked with the real AI.

## The second experiment

Planned on 26 December 2026, after seeing the first result: the check changed none of the 60 replies.

In the first run the AI was already told to use only the search result, so "before" meant "with rules, before the check". The second run asks the same 60 questions with the same search results, model and check, but with the rules sentence taken out of the AI's instructions (`prompt_without_rules.md`). It shows what the check does when the AI is not told to stick to the facts.

Run `python tools/run_experiment.py --without-rules`. It asks for a prediction first and saves it with the time. Replies go to `experiment/results/second/replies.csv`; the first run's file is not touched.

Decided before running it: each question is asked once, all 60 are scored with the same Right / Wrong / Gave up rules, and both runs are reported whatever the result. The website always keeps its rules.

## The follow-up tests

Planned in `PLAN_2.md` (saved before they were run, apart from test C). Data, instructions and `analyse.py` are in `followup/`. None of them calls OpenAI.

- **Planted errors:** the check stopped 149 of 210 false replies of the kinds it is built for (71%), 172 of 300 of all kinds (57%), and 4 of 120 honest replies by mistake (3%). No reply was left out. The first, simpler test used six lies written by the same AI that built the check and gave a much higher figure, so use this one.
- **Scoring:** two more AI scorers agreed with the first scores on 113 and 120 of 120 replies.
- **Using the describer's own doubt (exploratory):** wrong answers fell from 26 to 10 (scorer A) and from 22 to 6 (scorer B) out of 60, with no right answer lost. Most became "not found".

## The improved check

Planned in `PLAN_3.md`. Version 2 (commit 4e4dcb4, kept in `followup/reply_check_v2.py`) was finished before the 420 new test replies in `followup/lie_test_2.jsonl` were read or run. No reply was left out.

- Version 1 stopped 147 of 300 new false replies (49%). Version 2 stopped 264 (88%).
- Version 1 wrongly stopped 9 of 120 honest replies (8%). Version 2 stopped 13 (11%): 1 of 60 in English and 12 of 60 in Arabic.

The website uses version 2.1, which fixes those false alarms. It was changed after the test, so the numbers above do not describe it.

## The test on new clips

Planned in `PLAN_4.md` and `PLAN_5.md`. Clips, questions, replies and scores are in `new_clips/`. On ten clips that FoundIt had never seen, leaving out the things its own describer doubted cut wrong answers from 37 to 6 of 60, with no right answer lost.
