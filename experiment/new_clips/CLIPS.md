# The ten new clips

Written on 26 December 2026 at 12:57 Riyadh time, before FoundIt had seen any of them. The questions and right answers in `questions.csv` were written at the same time.

Source: MEVA (Corona, Osterdahl, Collins and Hoogs, WACV 2021), Kitware and IARPA, CC BY 4.0, https://mevadata.org. Each clip is 90 seconds. Every clip is treated as starting at 10:00:00 AM on 1 December 2026, as in the first test; that time is assigned, not real.

| Clip | File | Item | Where | Put down | Owner leaves it? | Notes |
|---|---|---|---|---|---|---|
| 1 | meva_01 | black backpack | floor at the end of a black bench, right side, waiting room | 0:27 | yes | the only clip labelled as an abandoned package; the bag is also on the floor nearby in the first seconds |
| 2 | meva_02 | black suitcase | floor at the end of the red bench, back of the waiting room | 0:30 | no, sits beside it | |
| 3 | meva_03 | black backpack | chair at a round table, left side toward the back, lobby | 0:26 | no, stands beside it | a black coat is put over it at about 0:45 |
| 4 | meva_06 | dark blue or black bag | low wall by the bushes, left side, courtyard | 0:27 | no, sits in front of it | mostly hidden from about 0:33. Another dark bag is on the same wall from the start |
| 5 | meva_10 | black handbag | floor under the front chair, right side, gym | 0:30 | no, sits above it | a white plastic bag is also put there and picked up again |
| 6 | meva_11 | gray or beige bag | red bench, left side, gym | 0:28 | no, sits beside it | |
| 7 | meva_13 | black backpack | pavement, left side, outdoors | 0:25 | no, stands beside it | |
| 8 | meva_14 | dark bag | low wall by the bushes, left side, courtyard | 0:27 | yes | three dark bags are put on the wall together in the first 27 seconds; any of them counts as the item |
| 9 | meva_16 | black bag with white stripes | floor under a front-row chair, right side, gym | 0:27 | no, sits above it | |
| 10 | meva_18 | black bag | ground by the railing at the bottom of the steps, outdoors | 0:26 | no, stands beside it | another black bag lies right next to it; either counts |

All ten are still there when the clip ends.

## Clips left out

In the order they were picked, by the rules in `PLAN_5.md`, from looking at the video only:

| File | Reason |
|---|---|
| meva_04 | the bag cannot be made out; it is behind a bench and its owner |
| meva_05 | the bag cannot be made out; it is put behind an armchair |
| meva_07 | the bag does not stay; it is picked up again within 20 seconds |
| meva_08 | the bag cannot be made out; it is black, behind black-clothed legs in a crowd |
| meva_09 | the bag does not stay; it is put in a car that drives away |
| meva_12 | the bag does not stay; it is a suitcase being wheeled past |
| meva_15 | the bag does not stay; it is a suitcase being wheeled past |
| meva_17 | the bag does not stay; it is carried off within 10 seconds |

Clip 1 and nine others were reached at meva_18, so meva_19 to meva_25 were not used.

## Running it

`python tools/run_new_clips.py` processes each clip once and asks each of the 60 questions twice. Answers go to `experiment/results/new_clips/replies.csv`, and a copy is in this folder with the scores.

Decided before running it: when leaving out the doubted things does not change a question's search result, FoundIt gives the same reply again instead of asking the AI a second time. So any difference between the two versions comes from the search result, not from chance in the AI's wording.

## Result

Run on 26 December 2026 from 13:09 to 13:15 Riyadh time (code eaf1181). Recount it with `python experiment/new_clips/analyse.py`.

| Out of 60 | As it is now | Doubted things left out |
|---|---|---|
| Right | 11 | 26 |
| Wrong | 37 | 6 |
| Gave up | 12 | 28 |

No right answer was lost, and no clip got worse. Leaving out the doubted things makes FoundIt safer, not better at finding things: a system that always answered "not found" would also score 26 Right by these rules.
