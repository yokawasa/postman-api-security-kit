# Explain results without overclaiming

`inspect` lists **structural candidates** inferred from OpenAPI. It does not know the actual access-control policy.

`propose` outputs a **draft** Security Profile, with policy suggestions but no execution approval.

`refine` reports whether a test is `blocked`, `ready`, `not_applicable`, `flow_required`, etc. Current readiness is based on profile declarations; it does not authenticate the developer's approval.

`generate_postman.py` emits a **generated** Collection only for supported, reviewed inputs. Seven standalone GET templates are supported (`AUTHZ-OBJ-001`, `AUTHZ-OBJ-004`, `AUTHZ-TENANT-001`, `AUTHZ-TENANT-003`, `AUTHZ-PROP-005`, `AUTHZ-PROP-006`, `AUTHZ-FUNC-008`). The remaining 48 definitions are declarative. The Skill supports unapproved drafts for the first three. Tenant lists, field visibility and role reads need manually reviewed bindings. A failed owner baseline leaves reader field visibility unknown. With a valid baseline, a protected key in a returned 200 record fails the reader rule even when IDs differ. Other record mismatches leave visibility unknown. Cross-tenant profiles need manual review after drafting.

Postman CLI results are **observed assertions**, not a proof of universal safety or OWASP compliance. A positive owner baseline and an explicit 403/404 denial both matter; a 401 is not a BOLA pass. Explain the API operation, expected rule, observed outcome and untested risks without revealing tokens or sensitive response bodies.

Explain `unbound` (no explicit operation binding), `blocked` (missing review or fixtures), `unsupported` (no renderer), and `not_applicable` (not applicable to that reviewed binding) without treating them as passes. Generated scenarios and JUnit assertions have different denominators. Skipped assertions are not verified; failed assertions require investigation, including whether valid fixtures and a legitimate owner baseline were used. Aggregate JUnit cannot prove executed or passed catalog-scenario counts, so report these as unknown.

With permission to run local commands, use `python scripts/coverage_report.py --package PACKAGE` for Markdown or add `--format json` for automation or `--format html` for a standalone offline page. Save output only with write permission to a new private file. Supply `--execution PATH` only for the matching runner summary. Never run tests to fill a missing report. Without command access, explain the supplied evidence and leave missing counts unknown. Structural candidates are distinct definitions with matching operations. Report binding counts separately. Keep operation paths and reports private.
