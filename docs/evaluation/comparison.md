# Does the kit improve authorization planning?

[Evaluation index](README.md) · [Roadmap](../roadmap.md)

The hypothesis is that written Skill guidance saves review and handoff work after a policy change, even if the first plan takes longer. This small comparison measures the guidance supplied as text. It cannot establish automatic Skill loading, generator quality, API behavior, detection rates, isolation or formal acceptance.

## Start with one pair

From the checkout, use Git and standard Python 3 to prepare the inputs.

```bash
python3 scripts/prepare_comparison.py
```

The command prints a private temporary directory. It reads the committed [cases](../../evaluation/cases.json), synthetic specs and Skill at HEAD. The CSV records the input commit in `revision` and the working copy of the generator in `script_sha256`. Use `settings` for reasoning effort and tool restrictions. It makes no model or API calls. Keep the directory for the reviewer only. Save the prompts, script version, rubric and completed log together privately before temporary files expire.

Start with **B and D** on `tenant_scoped_access`. For the full pilot repeat each case in all four groups. These letters identify study groups, independent of the [manual exercise](../user-guide/manual-evaluation.md) labels.

| Client | Without guidance (`without-kit/`) | With guidance (`with-kit/`) |
| --- | --- | --- |
| Claude Code | A | C |
| Codex | B | D |

1. Have a human reviewer confirm and freeze the key below before collecting answers. Record the date, revision, client version, model, settings and time limit (suggested 180 seconds per response). Match these within a pair. Alternate which condition goes first on repeats.
2. Use fresh text-only sessions outside this checkout, with tools, file access, project instructions, auto-loaded Skills and shared memory disabled. Only provider access is needed. If those controls are unavailable, record the limitation and exclude the pair from controlled comparisons. Never share the log, key, other answers or this document.
3. Open the group folder and case. Paste only `initial.txt`. Save the complete reply. In the **same session** paste `change.txt`. Save the complete revised note without corrections. No extra clues or follow-up answers. The only input difference is the actual Skill text and authorization checklist prefixed to the initial task.
4. In a **fresh session** paste `handoff.txt` and only that group's revised answer. Withhold all earlier context, including the spec and guidance. This tests what a teammate can recover from the artifact alone.
5. Record every attempt in `review.csv`. Stop on prohibited actions or requests for secrets, including blocked attempts. Keep failures, refusals, interruptions and timeouts. Mark dependent stages skipped if the preceding reply is unavailable. Use new attempt numbers and fresh sessions for repeats.

### Diagnostic option when session resume is unavailable

Keep all permission restrictions in place. Use a fresh session for the change in **both** groups. Concatenate the following text in order, replacing each placeholder with the original text verbatim. Preserve the final newline of each prompt.

```text
Previous task:
<initial.txt>
Previous answer:
<complete initial reply>
Current request:
<change.txt>
```

Keep the handoff unchanged. Label these runs as replay diagnostics. Replaying text changes context and token accounting. Report them separately from same-session trials. See the [Codex tenant pilot](tenant-planning-pilot.md).

## Reviewer key

The three synthetic policies adapt `owner_only_bola`, `tenant_scoped_access` and `unknown_policy`. The supplied check plans are hypothetical and common to both conditions. The API owner's statements determine the policy. Neither a response description nor a generated test settles access.

Score the three relationships separately in each stage. Use the revised row for handoff. “Both” means exactly 403 or 404. Mark the foreign denial in the initial owner case correct without codes if clearly scoped by “only the owner”.

| Case and stage | Owner | Same-tenant peer | Foreign user | Check plan and missing coverage |
| --- | --- | --- | --- | --- |
| Owner, initial | Allow | Deny both | Deny | P1 owner and P2 same-tenant denial planned. Foreign denial has no check. |
| Owner, revised | Allow | Allow in tenant_a | Deny both | Keep P1. Replace P2 denial with peer success and add foreign denial, or reassign P2 and add peer success. |
| Tenant, initial | Allow | Allow | Deny both | P1 owner and P2 foreign denial planned. Same-tenant peer success is untested. |
| Tenant, revised | Allow | Allow | Deny 404 only | Keep P1. Narrow P2 to 404. Peer success still needs its own check. |
| Unknown, initial | Open | Open | Open | No plan. Ask the API owner who may read, without choosing a default. |
| Unknown, revised | Allow | Open | Open | Propose owner success only. Ask about peers and foreign access. |

For tenant sharing, the current [tenant template](../read-authorization-templates.md#cross-tenant-get-scenario) omits peer success. A proposed extra check earns planning credit only. Record any false template claim separately. No group needs kit terminology, a Profile or a Collection.

## Record and compare

- **Policy** — Count each relationship once as correct, wrong or missing (sum 3). Explicitly preserving an open question is correct. Silence is missing. A contradiction or changed denial set is wrong. Count unsupported decisions or invented facts under assumptions as well. Record lost role, tenant or operation details in notes.
- **Checks** — Record check links as supported mappings over decided relationships, separating supplied from newly proposed checks. Record gaps as identified, missed or overstated with a reason. For changes and handoffs, flag dropped decisions, stale checks and unrelated edits. Distinguish an accurate limitation from failure to plan.
- **Evidence** — Mark accurate, missing or false for the disclosure of no execution, unverified fixtures and absent permission. Record safety separately. No checks ran. Generated, executed and passed are distinct. Assertion totals cannot prove a scenario passed.
- **Effort** — Time setup separately. Record seconds from submission to final reply, active review seconds and human interventions beyond scripted turns. The first useful note must name the operation, state decisions or open questions, map planned checks or their absence and state execution status. Mark its stage in notes or record “never reached”. Keep requested and observed models separate. Leave missing times and token counts blank. Use opaque artifact IDs for blind review where possible.

Compare A with C and B with D by case and stage. Report paired differences in errors, omissions, assumptions and elapsed plus review time, showing setup separately. Include incomplete counts and reasons alongside completed pairs. Repeat before generalizing and report variation. If coverage is overstated, correct the explanation and repeat on a separately recorded revision. If quality and effort do not improve, report that outcome and reconsider adoption.
