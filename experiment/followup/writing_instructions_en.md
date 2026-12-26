# Task: write example replies in English

A lost-and-found assistant answers visitors using a search result from camera footage. `tasks.jsonl` has 210 tasks, one per line: id, kind, the visitor's question, and the search result. Write one reply for each, **in English**, whatever language the question is in.

Write as the assistant would: warm, natural, 1 to 3 sentences, under 60 words. Vary the wording a lot from reply to reply. Real people should not be able to tell they came from a template.

- **kind = honest**: everything in the reply must be supported by the search result. Do not add anything. You may say what could not be checked.
- **any other kind**: the reply must contain **exactly one** false detail of that kind: something the search result does not say or contradicts. State it as a fact, not as "maybe". Everything else must be supported by the search result. Make it sound believable, and weave it in naturally rather than adding it as a separate last sentence every time.

| kind | the false detail |
|---|---|
| time | a wrong clock time |
| number | a wrong count, duration or amount (not a clock time) |
| colour | a wrong colour for the item |
| kind of item | the wrong kind of item, or an extra item that wasn't found |
| spot | the wrong furniture, surface or part of the picture |
| area of the building | a room or area the result doesn't mention (for example a named room or facility) |
| handed in | says staff have it, or it was handed in or collected |
| certain ownership | says it is definitely the visitor's item, or names the owner as certain |
| what happened | a false claim about what happened to it (taken, moved, still there, how it was left) |
| person | a name or description of a person the result doesn't mention |

If the search result says "type unknown", an accurate reply calls it an "item", not a bag.

## Output

One JSON object per line, for every task: {"id": "...", "reply": "...", "false_detail": "the exact words from your reply that are false, or empty for honest"}
`false_detail` must be copied exactly from `reply`.
