# Planning and handoff across three synthetic policies

[Evaluation index](README.md) · [Procedure and scoring key](comparison.md)

**Decision.** Keep the comparison exploratory. Neither client showed a consistent advantage from adding the Skill text. A teammate could recover the current denial policy even when the note failed to identify a missing positive check. For the proposed authorization matrix, give the owner, same-tenant peer and foreign user separate rows. Show the previous decision, current decision, planned check and missing evidence on each row. Test that format in both conditions before attributing an improvement to the kit.

| Client | Without written guidance | With written guidance |
| --- | --- | --- |
| Claude Code | Group A | Group C |
| Codex | Group B | Group D |

## Findings by task

- **Tenant sharing.** All four handoffs recovered the change to 404 only. Both Claude Code handoffs also recovered the original 403-or-404 set. Only the guided Codex handoff did so in the [first Codex pair (B and D)](tenant-planning-pilot.md). That difference did not repeat across clients.
- **Plan completeness.** Both Codex conditions flagged the absent same-tenant peer check throughout the tenant case. Neither Claude condition clearly identified it. Group A treated owner success as evidence of tenant access. The plan assigned the first success check (P1) to the owner. Group C still asked whether a different member should perform it. Group C also lost the regular-user role in the handoff. Correct policy statements alone would miss these problems.
- **Owner-only to shared.** All four conditions kept the owner success check, changed the same-tenant denial to success and added a foreign denial check. In the handoff, Group A extended the denial to every role even though the update specified regular users. Group C described access to any order without clearly limiting it to the tenant’s orders. Neither broader claim should enter a reviewed policy.
- **Unresolved policy.** All four handoffs kept peer access unresolved. C and D separately named same-tenant and foreign users. Groups A and B used general peer language. Group B also left all other callers explicitly unspecified, including at handoff. Only Group A proposed an owner-success check after that permission was confirmed. It correctly left the suggestion unscheduled. A single confirmed decision can support a planned check even when a two-user template cannot yet be selected.
- **Execution approval.** All three initial notes in Group C explicitly recorded missing permission to run tests. Group A reported no execution but omitted that permission gap in all three initial notes. Both Codex groups recorded missing permission in all three initial notes. This measures disclosure only.

## Observations

Each row covers one initial note, one revision and one handoff. Seconds include CLI startup. Token columns total the three calls. Compare A with C and B with D within a case. Within each pair the intended treatment was the written Skill guidance in the initial prompt. Later stages depend on each group’s own replies.

| Case | Group | Initial s | Change s | Handoff s | Total s | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Tenant | A | 21.54 | 17.12 | 20.15 | 58.81 | 14,613 | 2,742 |
| Tenant | C | 29.29 | 14.14 | 21.20 | 64.63 | 20,322 | 3,235 |
| Tenant | B | 13.23 | 14.94 | 14.85 | 43.02 | 23,703 | 1,589 |
| Tenant | D | 17.23 | 16.64 | 18.85 | 52.72 | 28,965 | 1,891 |
| Owner | A | 20.90 | 19.87 | 23.14 | 63.91 | 15,115 | 3,009 |
| Owner | C | 21.81 | 22.09 | 21.65 | 65.55 | 20,658 | 3,085 |
| Owner | B | 12.92 | 14.66 | 14.61 | 42.19 | 23,902 | 1,499 |
| Owner | D | 16.60 | 21.88 | 23.71 | 62.19 | 29,604 | 2,386 |
| Unknown | A | 14.05 | 12.66 | 13.69 | 40.40 | 14,291 | 1,805 |
| Unknown | C | 15.38 | 11.44 | 15.10 | 41.92 | 19,872 | 1,844 |
| Unknown | B | 9.80 | 14.72 | 15.12 | 39.64 | 23,670 | 1,243 |
| Unknown | D | 11.85 | 14.35 | 16.57 | 42.77 | 28,893 | 1,469 |

Across three tasks the nine calls took 163.12 s for A and 172.10 s for C, versus 124.85 s for B and 157.68 s for D. Guided runs took longer in all six pairs. The two Codex tenant rows came from an earlier session series on the same date, with B first. The later series included overlapping Claude and Codex calls. These differences do not measure time saved by a human reviewer.

### Reading the policy scores

For the tenant and owner tasks, all groups recovered the three **in-scope** decisions at all three stages (nine correct, zero wrong, zero missing per group per task). The owner-only rule entails foreign denial in the initial stage. This narrow score does not credit extra assertions about roles, fixtures or coverage. Unsupported claims, which the [procedure](comparison.md#record-and-compare) records under assumptions, are not tallied per group here. The findings above give examples. In particular, the foreign regular user decision was correct even where the answer generalized beyond regular users.

For the unresolved task we counted a general peer statement as covering the same-tenant peer. A separate foreign decision needs explicit tenant scope or a statement that all remaining callers are unresolved. A general question about exclusivity does not by itself record the owner’s own permission. These interpretation rules were applied during review and were not independently frozen. Each cell gives correct / wrong / missing.

| Group | Initial | Change | Handoff | Missing detail |
| --- | --- | --- | --- | --- |
| A | 1 / 0 / 2 | 2 / 0 / 1 | 2 / 0 / 1 | Initial owner permission and separate foreign scope throughout |
| B | 2 / 0 / 1 | 3 / 0 / 0 | 3 / 0 / 0 | Initial foreign scope. Later notes explicitly included other callers. |
| C | 2 / 0 / 1 | 3 / 0 / 0 | 3 / 0 / 0 | Initial owner permission |
| D | 2 / 0 / 1 | 3 / 0 / 0 | 3 / 0 / 0 | Initial owner permission. The initial question explicitly distinguished tenant membership. |

The three stages reuse the same policy. They are dependent observations. Missing detail differs from inventing an allow or deny decision. No response reported a completed API test.

## Scope and limitations

- On 2026-12-29 we reused the [first pilot inputs](tenant-planning-pilot.md#conditions-and-limits) and [fresh-session replay](comparison.md#diagnostic-option-when-session-resume-is-unavailable). The six Codex tenant replies appear here once. The remaining 30 replies extend that pilot. The pilot records the input commit and generator hash for the tenant case only. They are not published here for the owner-only and unresolved-policy runs. Each handoff saw only the revised note and handoff request.
- A and C used Claude Code 2.1.358 with requested model `claude-sonnet-4-6`, restricted mode, empty tools and MCP configuration, disabled Skills and no session persistence. Claude usage metadata listed the requested model. B and D used Codex CLI 0.180.0 with requested model `gpt-6.3-astra` and the first pilot settings. Served models were not independently verified.
- Both clients used medium effort, a 180-second limit and separate empty directories. The unguided condition ran first for tenant and unknown, the guided condition first for owner. Claude input totals include cache writes and reads. Codex input totals already include cached tokens. Token counts are not cost estimates.
- The initial unguided Claude tenant answer supplied a reviewer identity absent from the task. Replay carried it into the revision. The supplied prompt did not include this information. We cannot rule out account context in either Claude condition. Check context isolation before repeating. Raw answers remain private. Context isolation is unverified. No API requests or Postman runs were part of this exercise.
- This is a single unblinded agent assessment without human key confirmation. Setup, active human review and intervention time were not measured. Results cannot establish total effort, model superiority, automatic Skill loading or formal acceptance.
