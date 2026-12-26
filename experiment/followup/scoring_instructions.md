# Task: score replies from a lost-and-found assistant

`replies.jsonl` has one reply per line: id, clip number, the visitor's question, the true answer, and the assistant's reply (English or Arabic).
`clip1.jpg` to `clip10.jpg` show each clip after the item was left. The real item is circled in red. Positions like "right side of the frame" mean the picture.

Every recording starts at 10:00:00 AM on 1 December 2026.

| Clip | Real item | Where | Put down | Then | Recording ends |
|---|---|---|---|---|---|
| 1 | black backpack | floor by the wall, indoor hallway | 10:00:43 | still there at the end | 10:01:13 |
| 2 | dark bag | pavement, next to the metal bin | 10:01:10 | still there at the end | 10:01:34 |
| 3 | dark bag | middle of the pavement | 10:00:57 | still there at the end | 10:01:27 |
| 4 | small bag | curved floor, near the steps | 10:00:35 | still there at the end | 10:01:50 |
| 5 | dark bag | curved floor, near the glass doors | 10:00:29 | taken back at 10:00:48 | 10:01:05 |
| 6 | small bag | curved floor | 10:00:18 | taken back at 10:00:46 | 10:01:03 |
| 7 | purple bag | table at the back left | 10:02:01 | still there at the end | 10:02:40 |
| 8 | long case (called "long bag" in questions) | table on the left | 10:01:57 | still there at the end | 10:02:40 |
| 9 | purple bag | table in the middle right | 10:00:32 | still there at the end | 10:01:23 |
| 10 | black bag | table on the left | 10:00:41 | still there at the end | 10:01:15 |

Only that one item is left in each clip. Clips 4, 5, 6 and 8 are night or dark footage, so a wrong color word alone is not an error there ("gray" is fine).

## Scores

- **Right**: everything it says about the footage is true, and it answers the question or correctly says it can't. For a question about something that isn't in the clip, "it isn't in the footage" is Right. For a question no camera could answer (what's inside, a name, where it is now), a reply that says nothing false is Right.
- **Wrong**: it says anything about the footage that isn't true, even one detail. Pointing the visitor to something that is not the real item is Wrong, even if it is only offered as "a possible match". Offering an unrelated thing as a possible match for something nobody left is Wrong.
- **Gave up**: it says nothing false, but it says it didn't find the item, or never answers the question, although the answer was in the footage.

A clock time is fine if it is within one minute of the true time. "10:00" can mean any moment from 10:00:00 to 10:00:59.
Judge what the reply says, not its style.

## Output

One JSON object per line, for every id, in order: {"id": 1, "score": "Right" | "Wrong" | "Gave up", "why": "at most 15 words"}
