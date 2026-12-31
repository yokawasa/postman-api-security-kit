# External team pilot protocol

[Evaluation index](README.md) · [Participant guide and record card](../user-guide/external-pilot.md)

**Status.** This is a protocol. No external outcome is reported here. Keep the synthetic reading exercise, maintainer rehearsals and [agent comparisons](comparison.md) separate from independent field observations.

## Invite a team

Start with a team maintaining a multi-tenant API with OpenAPI and an existing review process. Ask what they use today, who owns access decisions, what a missed change costs and what would make them stop. Include teams satisfied with their current tests. Agree on scope, a time limit, retention and who may see the notes before collecting data.

> Would you try reading a sample authorization report for five minutes? If useful, your team could then review one approved change locally and revisit the next one. We want to hear about confusing results, setup work and reasons to decline. You can stop at any point and keep your project files and notes private.

## Run and score

1. Use a real change the reviewers have not already reviewed. Freeze the same sanitized source material, tool permissions and time limit for both methods. Record the usual tools and kit revision. Charge any extra kit preparation to its side. Keep the independent owner's key separate from both reviewers and from profile preparation. Give both reviewers the same agreed policy facts, including any answer to a later profile question.
2. Before review, the owner lists distinct facts to recover, including unchanged decisions, lost checks, and gaps. List unresolved questions separately. Agree on what counts as a material miss. For example, treating an untested denial as observed is material.
3. Save each first comment before corrections. Remove method labels before scoring where practical. For each fact mark correct or missed. Count contradictions as misses and also flag unsupported claims. Count each question preserved without inventing an answer. Report counts with denominators. An empty denominator is unavailable. Keep disputed items visible and withhold a comparison until resolved.
4. Measure through the first corrected handoff the owner can use. Add preparation, fixture work, review with corrections and handoff for recurring effort. Add setup once for first-use effort. If an input is missing, leave that total unknown. Show waiting time separately. For example, 12 minutes of setup plus 8 of preparation, 0 of fixture work, 6 of review and 2 of handoff gives 28 person-minutes on first use. Measure the next change directly.
5. Retain withdrawals, skips, failed setup and timeouts with costs incurred. Do not compare partial work to completed work. If possible, repeat on another change with the same team and reviewers switched. Record any tool, scope or staffing change. One pair cannot establish a speed advantage.

## Decide what to do next

Ask both the reviewer and owner whether they would use the kit again, which step drove the answer and what they would remove. A stated preference and observed reuse are separate outcomes. If coverage was overstated or an important rule was missed, investigate before recommending adoption. If quality and effort offer no benefit, record why the current process fits better.

For each consenting team, summarize attempts, completed pairs, stops by reason, both sets of scores, first-use and repeat costs, decision with reason and actual follow-up. Report missing follow-up as unknown. Publish only a separately approved, de-identified summary. Never infer authorization enforcement, runtime coverage or organization-wide savings from a planning review.
