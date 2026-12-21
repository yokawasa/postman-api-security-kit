# Publish the Japanese project brief with GitHub Pages

The shareable HTML is in [`site/index.html`](../site/index.html). It is a single-file static site; embedded CSS, SVG diagrams, and JavaScript do not require a build step or external assets.

## One-time repository setup

A repository administrator must select **Settings → Pages → Build and deployment → Source: GitHub Actions**. This setting is not changed by the PR itself.

Merge the PR that contains `.github/workflows/static-page.yml` and `site/index.html` into `main`. The single publishing workflow packages **only `site/`** in one job and deploys it from a dependent job. This avoids uploading the entire source repository and reduces the risk of GitHub's artifact-indexing race between upload and deployment. It runs on pushes to `main` when the site or workflow changes. A repository maintainer can also use **Actions → Publish project brief to GitHub Pages → Run workflow**.

Expected public URL after a successful GitHub Pages deployment:

`https://yokawasa.github.io/postman-api-security-kit/`

The website may return 404 until repository Pages has been enabled and the deployment has completed. Do not describe it as live before verifying the published page. The workflow does not build or publish the rest of the source repository.

## Content and maintenance

The project introduction is dated **December 21, 2026**. It intentionally distinguishes implemented features from proposed capabilities and indicates that PR #14 was unmerged at the time of writing. Update the HTML and its date when project implementation status changes; merging this PR does not update the claims automatically.

For printable sharing, use the browser's **Print → Save as PDF**. The included print stylesheet is A4-friendly.

## Security

GitHub Pages is public. Keep secrets, API tokens, personal data, and unapproved test fixtures out of `site/`. Only static project-presentation content belongs in the publish directory.

## Troubleshooting

The original deployment attempt ([Actions run 50735081458](https://github.com/yokawasa/postman-api-security-kit/actions/runs/50735081458)) successfully uploaded the `github-pages` artifact but `deploy-pages` immediately reported `Found 0 artifact(s)`. GitHub subsequently listed the uploaded artifact, confirming that the upload was not missing. The repository also had two Pages workflows, including one that uploaded the whole repository.

The fix keeps **one** Pages workflow (`static-page.yml`), uploads only the public `site/` directory, and separates uploading and deployment into dependent jobs. Trigger a **new workflow run** after merging the fix rather than repeatedly rerunning the same failed run: reruns can create additional `github-pages` artifacts under the original workflow run and introduce a second ambiguity.

If deployment still fails, inspect the *Deploy site* job and make sure **Settings → Pages → Build and deployment → Source** is set to **GitHub Actions**. A successful CI run confirms deployment; the public URL should then be checked separately.
