# Publish the Japanese project brief with GitHub Pages

The shareable HTML is in [`site/index.html`](../site/index.html). It is a single-file static site; embedded CSS, SVG diagrams, and JavaScript do not require a build step or external assets.

## One-time repository setup

A repository administrator must select **Settings → Pages → Build and deployment → Source: GitHub Actions**. This setting is not changed by the PR itself.

Merge the PR that contains `.github/workflows/deploy-pages.yml` and `site/index.html` into `main`. The workflow publishes `site/` on pushes to `main` that change the site or workflow. A repository maintainer can also use **Actions → Publish project brief to GitHub Pages → Run workflow**.

Expected public URL after a successful GitHub Pages deployment:

`https://yokawasa.github.io/postman-api-security-kit/`

The website may return 404 until repository Pages has been enabled and the deployment has completed. Do not describe it as live before verifying the published page. The workflow does not build or publish the rest of the source repository.

## Content and maintenance

The project introduction is dated **December 21, 2026**. It intentionally distinguishes implemented features from proposed capabilities and indicates that PR #14 was unmerged at the time of writing. Update the HTML and its date when project implementation status changes; merging this PR does not update the claims automatically.

For printable sharing, use the browser's **Print → Save as PDF**. The included print stylesheet is A4-friendly.

## Security

GitHub Pages is public. Keep secrets, API tokens, personal data, and unapproved test fixtures out of `site/`. Only static project-presentation content belongs in the publish directory.
