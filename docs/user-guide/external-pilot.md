# Try a change review with your team

[User Guide](README.md) · [Japanese](../ja/user-guide/external-pilot.md)

Would this report change a review decision? Start with a five-minute exercise in your browser. Participation is optional. Keep notes locally. No sign-in, installation or API access is needed for the exercise.

## 1. Read one example

Open the [synthetic tenant report](../../evaluation/tenant-review.md). Before expanding the answers, write the comment you would leave on this change. Which decisions changed? What was lost? Which gap was already there? What would you ask the owner before merging?

<details>
<summary>Compare your reading</summary>

The owner still has access and the foreign user is still denied. Two planned checks disappeared. Both were already blocked. The peer already lacked a matching check. Ask who may read the new summary and how the two checks will be replaced. Nothing ran. “No checks” means nothing is planned for that row. It gives no assurance.

</details>

Record anything you misread or had to look up. You can stop here. This exercise only tests readability.

## 2. Try one real change privately

Choose a small, approved change that neither reviewer has reviewed. Before collecting notes, agree on scope, who can read them, how long to keep them and what counts as a material miss. Give both reviewers the same source material, tool permissions and time limit.

Agree on the policy facts first and give both reviewers the same ones. Someone without the answer key checks the profiles. If only the key holder can answer a profile question, they answer in writing and share it with both reviewers. Before the trial, the API owner writes a separate answer key covering changed and unchanged decisions, gaps and unresolved questions. Store the key privately outside Git under the agreed access and retention rules. Keep it from both reviewers and anyone preparing or checking profiles. One reviewer uses the usual process. The other prepares the profiles and uses the kit. Save both first comments independently before discussing them. Then each reviewer corrects their comment and hands it to the owner. Timing stops when the owner has a version they can use.

Use [installation](installation.md) once. Keep sanitized inputs in a private directory outside Git. Prepare [reviewed profiles](your-openapi.md) for both revisions. Count that work toward the kit reviewer's time limit. If either profile is impractical, record the obstacle and stop. Never include credentials, personal data or live identifiers. No model, Postman, VM or running server is required.

From the repository root, replace the directory below. Record the kit revision and read the report locally.

```bash
source .venv/bin/activate
git rev-parse HEAD
trial="$HOME/private-pilot"
python scripts/authorization_regression.py \
  --previous-spec "$trial/before.yaml" --previous-profile "$trial/before-profile.yaml" \
  --spec "$trial/after.yaml" --profile "$trial/after-profile.yaml"
```

A failed or [skipped comparison](authorization-regression.md) needs a note. Keep the time spent. On the next change, swap reviewers and reuse the previous profile where appropriate. With just one reviewer, record usability observations only.

## 3. Copy this card into private notes

Use one card per change. Count active person-minutes across contributors once. Use 0 for measured zero and ? for missing values. Record waiting separately.

```text
Exercise / external change / follow-up
Kit revision and private change reference
Review method, roles and time limit
Usual process | Kit
  One-time setup minutes
  Profile or equivalent preparation minutes
  Fixture work minutes
  Review and corrections minutes
  Handoff minutes
  Waiting minutes (excluded)
  Correct items / expected items
  Missed items and unsupported claims
  Open questions preserved / expected
  Completed / stopped / skipped and why
Independent owner's verdict and remaining disagreement
Would use again / undecided / decline and why
Next change, responsible role and review date
```

The owner scores both comments using the [pilot protocol](../evaluation/external-pilot.md). Keep the card, reports and source files private. If your team agrees to share feedback, send only approved aggregate counts, time totals and a paraphrased reason through an agreed private channel. Do not post project details in public issues.
