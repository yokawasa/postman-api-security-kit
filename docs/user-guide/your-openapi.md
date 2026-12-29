# Inspect your own OpenAPI file offline

[User Guide](README.md) · [Japanese](../ja/user-guide/your-openapi.md)

Use a local file you are allowed to process. No AI client, Postman installation or running API is needed. You will get a list of candidate operations, a Security Profile to review and a report explaining which tests can be generated.

## 1. Select your file

Finish [setup](installation.md). Run the commands from the repository root in one terminal. Try the sample unchanged first. For your own run, replace the `spec=` line with a path such as `spec="$HOME/Documents/My API/openapi.yaml"`. Keep private files outside Git. Use a local copy stripped of credentials, personal information and live identifiers.

```bash
source .venv/bin/activate
spec=examples/openapi/orders.yaml
work=$(mktemp -d)
echo "$work"
python scripts/skill_workflow.py readiness --spec "$spec"
```

Keep the printed directory path. It contains temporary files. Store reviewed work in an approved private location before leaving the session.

Of five operations in the sample, only `GET /orders/{orderId}` qualifies for guided planning. Nineteen of 54 definitions have structural matches. Two template IDs match this one read. The specification cannot tell you whether owner-only access or tenant sharing applies. If the intended operation is missing, stop the guided draft and review scope.

## Check readiness at a glance

Without a profile, review and fixture counts are unknown. Try the bundled orders sample with its matching profile.

```bash
python scripts/skill_workflow.py readiness --spec examples/openapi/orders.yaml \
  --profile examples/security-profile.example.yaml
```

Here no binding awaits review, but one is `blocked`. Two actors and one resource are unverified, and authorization and isolation remain outstanding. Replace both paths together for your files. Counts cover the entire profile and shared fixture requirements count once.

Add `--json` to find each original rule by its zero-based `profile.bindings[].index` and see its `missing` categories. Operations without a matching binding are marked separately from those with only excluded bindings. Keep reports private because they include operation paths. Exit code 0 means the check completed. A declared `ready` binding still needs a separate generation check and execution approval.

Try asking an agent, “Check readiness locally for this specification and profile. Summarize remaining gaps and give me one next step. Do not change files or contact an API.”

## 2. Review the starter profile

```bash
profile="$work/profile.yaml"
python scripts/security_profile.py init --spec "$spec" --output "$profile"
python scripts/security_profile.py validate --spec "$spec" --profile "$profile"
python scripts/profile_review.py status --spec "$spec" --profile "$profile"
```

Open the printed directory's `profile.yaml` locally. The profile records facts the specification cannot establish. Ask the API owner these questions before editing.

| Question | What to review |
| --- | --- |
| Who owns the resource? | Match the owner and resource fixture aliases to controlled test data. |
| Who else can read it? | Confirm user roles, tenant boundaries and sharing rules. |
| What should a denied read return? | Record only documented responses. The supported denial codes are 403 and 404. |
| Who authorized testing and where? | Check the approved scope, isolated environment and verified test fixtures separately. |

Never paste tokens or real object IDs into the profile. Keep unknowns unresolved. After edits rerun only `validate` and `status`. Running `init` again starts another profile. See [Security Profile](security-profile.md) for the fields and [the example](../../examples/security-profile.example.yaml) for structure.

## 3. Preview generation

Use the unchanged sample profile for this check. For your own specification, review the paired profile first. Use a fresh output directory each time.

```bash
python scripts/generate_postman.py --spec "$spec" --profile "$profile" --output "$work/package"
python -m json.tool "$work/package/coverage-manifest.json" | sed -n '1,40p'
```

For the unedited orders sample, expect a valid profile with zero ready bindings and an empty Collection. A typical summary line is `Generated scenarios: 0 (0 requests)`.

| File inside `package/` | What to check |
| --- | --- |
| `coverage-manifest.json` | Find your operation in `outcomes` and review why it was blocked or skipped. |
| `security.collection.json` | An empty `item` array means no runnable scenario was generated. |
| `security.environment.json` | Blank values are intentional. Keep any populated copy private. |

Do not change approval flags just to populate the Collection. A generated scenario still has no pass/fail result. For a runnable example use the separate [localhost demo](getting-started.md). For further context see [generation](generating-tests.md) and [results](interpreting-results.md).
