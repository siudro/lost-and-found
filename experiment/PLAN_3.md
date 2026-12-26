# Plan for improving the check

Written on 26 December 2026, before the new test replies were read and before the check was changed.

- **Old version:** `app/ai/reply_check.py` at commit e95b070, the version used in every earlier test.
- **Used for improving it:** the 420 replies in `followup/lie_test.jsonl` and the 120 replies from the two AI runs. Results on these are not evidence that the new version is better.
- **Used for the test:** 420 new replies (300 with one false detail, 120 honest, half in each language), written by AI writers (Claude Opus, one per language) with the same instructions as before. Half are based on the experiment's search results and half on 60 invented ones with other items, places and times. The writers are not shown the check. The new version is finished and committed before anyone reads or runs the new replies.
- **Main result:** the share of the 300 false replies stopped by the old and new versions, on the same replies, and the share of the 120 honest replies stopped by mistake. Also reported by kind of error and language.
- A planted reply is left out only if its detail is not actually false or it breaks the instructions. An honest reply is left out only if it contains an unsupported detail. This is decided without looking at the check's result, and left-out replies are listed.
- The new version is tested once. If it is changed after that, this test no longer counts for it.
