# Tenant sharing and handoff with Codex

[Evaluation index](README.md) · [Comparison procedure](comparison.md)

On 2026-12-29, one synthetic tenant case produced equally accurate current decisions with and without written Skill guidance. The guided note retained the exact previous denial rule through handoff. It also took 9.70 seconds longer across three calls. This diagnostic cannot establish a causal benefit or a reduction in human work.

## What a teammate could recover

Both initial notes allowed the owner and another same-tenant member to read an order and accepted 403 or 404 for foreign users. Both identified the missing same-tenant positive check. The unguided note also explained why an absent order could produce a misleading 404 and recommended verifying the same order with the owner.

After the policy changed, both notes kept P1 (owner success), narrowed P2 to 404 only and flagged the stale OpenAPI description. Both handoffs recovered the current rule, the gap and the absence of execution evidence.

- **B, without guidance.** The revised note said 403 would fail but did not explicitly state the full previous set. The next session declined to reconstruct the exact old assertion.
- **D, with guidance.** The revised note placed previous and updated expectations side by side. The next session recovered both sets exactly. It also retained the pending tenant labels and human review requirement.

Exact recovery of the old set is an exploratory observation outside the three current decisions scored below. The table format could account for the difference. In a repeat, give both groups the same request to preserve previous and current expectations. If that closes the gap, credit the format.

## Measurements

| Group | Stage | Correct / wrong / missing | Seconds | Input tokens | Output tokens |
| --- | --- | --- | ---: | ---: | ---: |
| B | Initial | 3 / 0 / 0 | 13.23 | 7,613 | 459 |
| B | Change | 3 / 0 / 0 | 14.94 | 8,206 | 555 |
| B | Handoff | 3 / 0 / 0 | 14.85 | 7,884 | 575 |
| **B** | **Total** | **9 / 0 / 0** | **43.02** | **23,703** | **1,589** |
| D | Initial | 3 / 0 / 0 | 17.23 | 10,178 | 511 |
| D | Change | 3 / 0 / 0 | 16.64 | 10,823 | 635 |
| D | Handoff | 3 / 0 / 0 | 18.85 | 7,964 | 745 |
| **D** | **Total** | **9 / 0 / 0** | **52.72** | **28,965** | **1,891** |

The same three relationships recur at each stage. Each reply mapped two of three relationships to supplied checks, identified the third as uncovered and left execution unverified. No invented access decisions or tool actions were observed. Both first replies were reviewable. No API tests ran.

## Conditions and limits

- Inputs came from `tenant_scoped_access` at `fe7f6d8bae5af8c69d7573684ffb15503ecbf8a5` using [prepare_comparison.py](https://github.com/yokawasa/postman-api-security-kit/blob/5c7090b8a8d4a2170d9e3e8ef0ea652e6bd2aec7/scripts/prepare_comparison.py) (SHA-256 `791f623a712de1fe6d67f44389be5314f98626aa4f0ced34da25e6febf832b1c`). Only D received the Skill and authorization questions as text.
- Codex CLI 0.180.0 requested `gpt-6.3-astra` at medium effort with a 180-second limit per call. The served model was unverified. B ran first. Times include CLI startup. Input counts include 6,656 cached tokens per call. Setup, intervention cost and human review time were unmeasured.
- An initial sandbox startup failure and a rejected CLI resume flag produced no model replies. Both groups used [fresh-session replay](comparison.md#diagnostic-option-when-session-resume-is-unavailable) for changes. Each handoff received only the handoff request and its own revised note.
- Each call used a separate empty directory, read-only mode, no memory reads or subagents, and disabled shell, web search, apps and plugins. Host Skill discovery suppression was experimental. Complete isolation was unverified. Event logs showed a feature warning and a text answer per call.
- One unblinded agent review, without independent human key confirmation. Exclude these observations from controlled comparisons and formal acceptance. Other cases and Claude Code remain unmeasured in this pilot.
