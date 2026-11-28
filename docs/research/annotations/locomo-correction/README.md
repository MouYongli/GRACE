# LoCoMo extraction correction (E009 input)

Correction of the final writer's LoCoMo dev extraction, shared ingest `E007-20261128T174115Z-1b02` (conv-26, conv-49; 559 review items). Every file here uses the export format of the review page `web/human-reviewer/locomo/correction/` (one JSON record per decision; see `web/human-reviewer/README.md`), which `python -m grace.cli.annotate.locomo_correction apply` reads.

**Status: agent decisions, human review pending.** By the user's decision of 2026-11-29, agents did the correction instead of a human annotator. No record here is a human decision. Each record is marked with `annotator` (the agent), `basis` and `review: "pending-human"`. A human reviewer can load `corrections-agent-final.jsonl` into the page (`Import labels`) and change any decision there.

| File | Content |
| --- | --- |
| `proposals-agent-w01.jsonl` | First pass (agent `w01`): one proposal per item, plus 13 proposed additions (`p<version>.<n>`) |
| `labels-agent-w02-blind.jsonl` | Second pass (agent `w02`), made without seeing w01's proposals: every item decided, plus 24 additions (`h<version>.<n>`); `basis: "agent"` |
| `agreement-w01-w02.json` | Agreement between the two passes: Cohen's kappa on accept/reject/edit, matching of additions and change events, and which pass the final decision follows |
| `corrections-agent-final.jsonl` | The adjudicated, complete export (`apply --require-complete` accepts it). `basis: "agent-agreed"` means both passes made the same decision; `"agent-adjudicated"` means they differed, or only one pass proposed the addition, and `adjudication` gives the reason in one line |

## Guidelines (w02 pass and adjudication)

- **G1 Accept** a claim when its message states it (the speaker's own words, or a statement about the other person that the conversation confirms). Accept a claim placed one message early only when it is stated in the same exchange and no question is involved. Wording or predicate choice alone is no reason to edit.
- **G2 Edit** a claim when it is stated but a field is wrong: the subject or object, a predicate that misreads the sentence (for example a pet recorded as `hasChild`, or `employmentStatus 'married'`), or a time expression that is not a time.
- **G3 Reject** a claim that is not stated, is only asked in a question (the answer, if any, is added at the message that gives it), is garbled or vacuous, or duplicates a claim that is still current. The adjudication also adopted w01's rule that the same mention repeated within one message is rejected once.
- **G4 Mentions** (later stances on an earlier claim): accept a mention when the message restates the same proposition. Reject it when the message is about a different event or instance, or when the mentioned claim was rejected.
- **G5 Endings.** A plan ends when the message reports it carried out or given up: a fulfilled plan is an ending. An ongoing activity or state ends when the message says it no longer holds now. A current break (for example "had to take a break from pottery" after an injury) counts as an ending, and resuming would be a new claim. Past events never end.
- **G5b** A one-off lapse in a habit, followed by the intent to keep going ("gave in and bought some unhealthy snacks ... gotta do better"), is not an ending. A re-injury does not end the earlier injury.
- **G6 Supersessions.** A new value supersedes the old one when the two cannot both describe the speaker's current state, with the same subject and predicate: in a relationship, then married; "no changes, still enjoying soda", then reducing it. A claim is a `correction` only when the speaker says an earlier statement was wrong. There was no such case.
- **G7 Missed claims** are added when they matter for change events: new states, plans and list members, and claims that replace a rejected or misplaced one. The aim is not exhaustive recall of every fact.
- **G8** When a mention is rejected because it names a different event (another camping trip, another painting, another parade or injury), the new event is added as its own claim.
