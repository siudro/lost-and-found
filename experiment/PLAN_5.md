# Change to the plan for the test on new clips (MEVA)

Written on 26 December 2026 at 12:18 Riyadh time, before FoundIt had seen any MEVA clip.

**Why it changed.** The plan in PLAN_4.md looked for the label `person_abandons_package`. The public labels hold only one of these in 2,212 label files, so that rule gives one clip, not ten.

**What was known when this was written.** That one clip had been looked at, and the names and counts of all labels had been read (5,109 are `person_puts_down_object`). No other clip had been opened, and FoundIt had not been run on anything from MEVA.

**What changes: how clips are found.** The one `person_abandons_package` clip stays as clip 1. The others come from `person_puts_down_object`, using the labels only:

1. The object is labelled as a bag.
2. The moment leaves at least 25 seconds of video before it and 60 after it (as before).
3. In the 60 seconds after it, nobody is labelled as picking up an object in the same place (overlap with the bag above 0.2).
4. The bag's box is at least 48 pixels on its shorter side in the 1920-pixel video, so that a person can see it.
5. At most one clip for any five-minute period and three from one camera, counting clip 1 (as before).
6. The rest are put in a random order with the seed 2026, and the first 24 are cut.

Before FoundIt sees them, clips are left out, in order, only if the camera moves, the bag cannot be made out by eye, the label is wrong, or the bag does not stay where it was put for 60 seconds. Clip 1 and the first nine others that remain are used. Every clip left out is listed with its reason.

**What this means for the test.** The owner may stay near the bag, so these are not all abandoned items. Whether the owner left is noted for each clip and reported. The question being tested is about real items against things that are not items, so a real bag in new footage is a fair test of it.

**What stays the same.** Everything else in PLAN_4.md: the question, the number and types of questions, both runs, the scoring, the main result, and reporting it whatever it is.
