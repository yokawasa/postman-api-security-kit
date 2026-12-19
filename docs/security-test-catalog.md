# Security Test Catalog — Phase 3

The project now contains **54 published declarative attack cases**. These are *policy-driven test definitions* and **not yet executable Postman tests**. Catalog publication is not an assertion of vulnerability detection, test execution or compliance certification.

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

## Framework references

`mappings/tests/*.yaml` contains **provisional, partial** test-to-control associations for selected categories from OWASP API Security Top 10, ASVS, WSTG, ASTF and MITRE CWE. These are test-coverage hypotheses for human review, **not** evidence that the guideline is fully covered. A single test may be associated with several controls and can still require a target-specific policy model.

The broad `mappings/*.yaml` files continue to represent only family-level relationships. Neither mapping layer is a compliance certification.

## Validation

```bash
python -m pip install -r requirements-dev.txt
python scripts/validate_knowledge.py
python scripts/validate_catalog.py
python scripts/validate_test_mappings.py
python -m unittest discover -s tests -v
```

The validator checks inventory completeness, ID integrity, existence of all referenced controls and tests, mandatory rationales, and the absence of unindexed YAML cases. It does not judge whether each case correctly models a particular real-world API. Review this before generating requests in subsequent phases.
