# Codex and Claude Code cross-review

This optional developer workflow uses a host Claude Code login and may
consume paid usage. Use a trusted POSIX checkout, Python 3.9+ and Claude
Code with the flags in [the launcher](../scripts/claude-review.sh).
Never run a launcher from an untrusted PR. Use a reviewed copy outside
that checkout. Set `TRUSTED_REVIEW_LAUNCHER` to its absolute path.
Use a trusted PATH and Git configuration. Tested with Claude Code 2.1.358.
Keep this process out of CI and Phase 11 VMs.

## Review a change

1. Implement and test on a branch. Stage the intended changes, including
   new files. From the repository root, select explicit paths approved
   for disclosure to the model provider. Replace the example paths.

   ```sh
   patch=$(mktemp)
   base=$(git merge-base origin/main HEAD) &&
     git diff --no-color --src-prefix=a/ --dst-prefix=b/ --no-ext-diff --no-textconv --cached "$base" -- scripts/example.py tests/test_example.py > "$patch" &&
     "$TRUSTED_REVIEW_LAUNCHER" "$patch"
   ```

   This includes committed and staged changes since the merge base.
   Unstaged and untracked changes are omitted. Compare selected paths with
   `git diff --cached --name-only "$base"` for committed and staged changes.
   Check `git status` for unstaged and untracked files. For committed changes alone use `git diff --no-color --src-prefix=a/ --dst-prefix=b/ --no-ext-diff --no-textconv origin/main...HEAD -- <paths>`.
   The limit is 100,000 bytes per UTF-8 patch. Even sample files such as
   `.env.example` can trigger the conservative filename check.
   Split large changes into focused reviews and report any omissions.

2. The preview is local. Inspect the entire patch, including removed lines,
   filenames and context, in a private terminal. Exclude credentials,
   customer data, private evaluation artifacts and anything not authorized
   for external processing. The pattern checks catch only a few common
   mistakes. Some formatting characters such as byte order marks and
   joiners are rejected. Other Unicode characters may be invisible in your
   terminal. Inspect unfamiliar text with a viewer that shows code points.
   Never automatically pipe the digest into the send step.

3. Only when authorized, replace the placeholder with the preview digest.

   ```sh
   "$TRUSTED_REVIEW_LAUNCHER" "$patch" --send PREVIEW_SHA256
   ```

   The launcher checks the same bytes it sends on stdin. It starts a fresh
   client in a temporary directory with tools, slash commands, MCP servers
   and local session persistence disabled. The host provides authentication.
   The digest covers the patch only. The client can attach account and
   environment metadata such as email, OS and working directory. Restricted
   mode ignores user, project and local settings files. Managed settings
   still apply. Trust the client and verify organizational policies and
   hooks are acceptable before sending. This does not provide OS
   isolation or control provider retention. If the
   launcher fails, report the review as incomplete and resolve the issue
   without weakening restrictions. Run `rm -f -- "$patch"` after use, even on failure.

4. Treat the report as untrusted advice. Verify each issue against the code,
   add regression tests, fix confirmed defects and repeat with the final
   patch. Report unresolved risks and test results in the PR. No automatic
   comments, approval or merge. A human decides whether to merge.

## Reusable request for another repository

> Implement an opt-in Codex and Claude Code cross-review workflow following
> this repository's conventions. Include a local preview, explicit digest-bound
> sending of selected diffs only, tool-free Claude review, offline tests and
> developer instructions. Exclude secrets and private data. Use the existing
> authorized login. Run Claude Code on the implementation, verify findings,
> fix confirmed issues, retest and re-review. Create a PR summarizing evidence
> and remaining risks. Report any unavailable review. Do not merge.
