# Plan for the test on new clips (MEVA)

Written on 26 December 2026, before any MEVA clip or label was opened.

**Question.** Does leaving out things that FoundIt's own describer doubts ("this may not be an item") reduce wrong answers on clips that did not suggest the idea?

**Clips.** MEVA (Corona et al., WACV 2021), CC BY 4.0. `tools/get_meva_clips.py` picks them from the official labels:

1. Every label `person_abandons_package` in the public annotations, in a ground-camera clip that can be downloaded.
2. The moment must leave at least 25 seconds of video before it and 60 after it.
3. At most one clip for any five-minute period (cameras overlap) and at most three from one camera.
4. The rest are put in a random order with a fixed seed (2026) and the first 16 are cut, from 25 seconds before the moment to 65 after.

Then, before FoundIt sees any of them, clips are left out in this order only if the camera moves, the item cannot be made out by eye, or the label is wrong. The first 10 that remain are used. Every clip left out is listed with its reason. Clips are not left out because FoundIt does badly on them. If fewer than 10 remain, all of them are used.

**Questions.** Six per clip, the same types as before (three real, three trick; half in each language), with the right answers written from the video and the labels before FoundIt runs.

**Runs.** FoundIt processes each clip once. Each question is then asked twice with GPT-4o mini: with the search as it is now, and with doubted things left out. FoundIt, its instructions and the check (version 2.1) are not changed after this plan, except for the switch that leaves doubted things out.

**Scoring.** What the visitor would see is scored Right, Wrong or Gave up by two AI scorers who do not know which version a reply came from, with the same rules as before. If they differ, Claude's first score, given the same way, decides.

**Main result.** Wrong answers out of 60 with and without the doubted things. Also reported: right answers lost, answers that became "gave up", and each clip separately. The result is reported whatever it is.
