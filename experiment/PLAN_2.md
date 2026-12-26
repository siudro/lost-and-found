# Plan for the follow-up tests

Written on 26 December 2026, after both AI runs and before the tests below were run. None of them calls OpenAI. The check (`app/ai/reply_check.py`) is not changed.

## A. Bigger test with planted errors

- 300 replies that each contain exactly one false detail, plus 120 honest replies. Half English, half Arabic.
- They are written by AI writers (Claude Sonnet, one per language) that are given only the search results from the experiment. They are not shown the check, its word lists, its tests or the earlier planted lies.
- Ten kinds of false detail, 15 each per language: time, number, colour, kind of item, spot (furniture or part of the picture), area of the building, handed in to staff, certain ownership, what happened to the item, and a person's name or description.
- Expected before running: the check is meant to cover time, number, colour, kind of item, spot, handed in and ownership. It has no rule for areas of the building, what happened, or people.
- A planted reply is left out only if its detail is not actually false, or if it breaks the instructions. An honest reply is left out only if it really contains an unsupported detail. Left-out replies are counted and listed.
- Reported: share of planted errors stopped and share of honest replies stopped, by kind and by language, with 95% Wilson intervals.

## B. Independent scoring

- Every different reply from both runs, before and after the check, is scored again as Right, Wrong or Gave up by two AI raters (Claude Sonnet and Claude Opus), working separately.
- They get the question, the facts about the clip, and a picture of the clip with the real item circled. Replies are shuffled. They are not told the first scores, which run a reply came from, or what the experiment is testing.
- Reported: agreement and Cohen's kappa for each pair of scorers, and the totals under the majority score. If all three differ, the reply counts as Wrong.
- These raters are AI models, not people. That will be stated.

## C. Using the describer's own doubt (exploratory)

- Already looked at before this plan was written, so it is exploratory.
- When FoundIt's describer looks at a detected thing it can say "this may not be an item". FoundIt keeps the thing and does not tell the visitor. The search is repeated on copies of the databases with those things removed.
- Compared on FoundIt's own composed text, without AI wording, for all 60 questions, with and without those things. The raters in B score both, mixed in with the rest.
- This is tested on the same clips that suggested it, so it needs new clips to be confirmed.
