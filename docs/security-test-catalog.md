# Security Test Catalog

The project now contains **54 published declarative attack cases**. These are *policy-driven test definitions*, **not 54 executable Postman tests**. Only `AUTHZ-OBJ-001`, `AUTHZ-OBJ-004` and `AUTHZ-TENANT-001` currently have supported, non-mutating standalone GET renderers. Catalog publication is not an assertion of vulnerability detection, test execution or compliance certification.

## Inventory

| Test family | Count | Focus |
| --- | ---: | --- |
| AUTHZ-OBJ | 10 | Object ownership, nested relationships and bulk access |
| AUTHZ-PROP | 8 | Protected properties, writes and selective reads |
| AUTHZ-FUNC | 7 | Privileged functions and alternate access routes |
| AUTHZ-TENANT | 5 | Tenant isolation and cross-tenant references |
| AUTHN-IDENTITY | 4 | Missing or invalid authentication |
| AUTHN-TOKEN | 4 | Expiry, revocation, issuer and audience |
| BIZ-FLOW | 6 | Mandatory workflow and state-order invariants |
| BIZ-REPLAY | 4 | Single-use and repeated-request invariants |
| BIZ-ABUSE | 3 | Bounded business abuse scenarios |
| DATA-EXPOSURE | 3 | Error, expansion and pagination disclosure |

See [catalog index](../catalog/catalog.yaml) and [authoring guide](./catalog-authoring-guide.md).

## Execution boundaries

Every definition requires an **explicitly authorized, disposable test environment**. Catalog descriptions do not authorize probing public or production systems. Mutable requests are marked as such and require fixture restoration; destructive requests are not considered production safe. API-side side effects must be verified separately from response status.

OpenAPI may reveal paths and request shapes, but cannot establish user ownership or permissible workflow transitions. Consequently, the declarations retain Security Profile and business-flow prerequisites even when the OpenAPI surface suggests a matching endpoint. Target status codes are *illustrative* and should be overridden with the target's documented authorization contract before execution.

Before a case is marked executable, a target-specific review must identify the actors and fixtures, document the permitted state transitions and limits, replace illustrative status lists with the target contract, and define independently observable forbidden effects. Missing policy or observation data must block generation for that case, rather than defaulting to a status-only assertion. The catalog itself does not implement a generator or establish execution readiness.

For example, `BIZ-ABUSE-001` uses `decision: invariant`: a 200/201 response may represent an idempotent reply, not another successful redemption. A target binding must specify the campaign limit, the participating accounts, the initial redemption count, and a bounded number of attempts. It must then verify that the final redemption count and credited benefits do not exceed that limit. A 2xx response with excess credit fails; a 4xx response with excess credit also fails. The generic status list is not a pass criterion or a runnable default.

## Framework references

`mappings/tests/*.yaml` contains **provisional, partial** test-to-control associations for selected categories from OWASP API Security Top 10, ASVS, WSTG, ASTF and MITRE CWE. These are test-coverage hypotheses for human review, **not** evidence that the guideline is fully covered. A single test may be associated with several controls and can still require a target-specific policy model.

The broad `mappings/*.yaml` files continue to represent only family-level relationships. Neither mapping layer is a compliance certification.

Every test-to-control association must use a family already linked to that control in the same framework version's family-level mapping. New relationships require an explicit, justified change to the family mapping as well as the test mapping.

During PR #4 review, broad workflow/replay associations with ASTF API6, replay associations with API Top 10 API6, workflow associations with ASVS V8.2.4, and tenant associations with CWE-863 were removed. Tenant cases retain ASVS V8.4.1 and API1 references; workflow cases retain API6 and CWE-841 references. The CWE-841 family mapping now explicitly includes `BIZ-REPLAY`: the four published cases concern repeating a consumed business action without restoring its required workflow state. This is a provisional interpretation of [CWE-841's workflow definition](https://cwe.mitre.org/data/definitions/841.html), not a claim that all replay flaws are CWE-841.

## Validation

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python scripts/validate_test_mappings.py
python -m unittest discover -s tests -v
```

The validator checks inventory completeness, ID integrity, existence of all referenced controls and tests, consistency with family-level mappings, mandatory rationales, and the absence of unindexed YAML cases. It reports malformed registry and mapping structures as validation errors. It does not judge whether each case correctly models a particular real-world API. Review this before generating requests in subsequent phases.
