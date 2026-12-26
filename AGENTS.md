# Codex Project Rules

Read and follow [CLAUDE.md](CLAUDE.md) for shared project rules.

## Commit Attribution

Include the following trailer in every commit created by Codex:

```text
Co-authored-by: Codex <codex@openai.com>
```

## Cross-review

When asked to obtain a Claude Code review, follow the [cross-review procedure](docs/cross-review.md).
Use a reviewed launcher outside the change under review. Send only
authorized, inspected diffs. Verify each finding independently, test fixes
and request another review of the updated patch. Report outstanding issues
and unavailable reviews explicitly. Leave merging to a human.
