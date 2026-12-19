#!/usr/bin/env python3
"""Check local Markdown links throughout repository docs and README."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from urllib.parse import unquote

# Only local Markdown links are checked. External pages are outside this job.
LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")


def validate(root: Path) -> list[str]:
    errors = []
    paths = [root / "README.md", *sorted((root / "docs").rglob("*.md"))]
    for md in paths:
        if not md.exists():
            errors.append(f"missing Markdown file: {md}")
            continue
        fenced = False
        for number, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fenced = not fenced
                continue
            if fenced:
                continue
            for raw in LINK.findall(line):
                value = raw.split()[0].strip("<>")
                if value.startswith(("https://", "http://", "mailto:", "#")):
                    continue
                target = unquote(value.split("#", 1)[0])
                if not target:
                    continue
                if not (md.parent / target).exists():
                    errors.append(f"{md.relative_to(root)}:{number}: missing target {target}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    root = parser.parse_args().root
    errors = validate(root)
    for error in errors:
        print("ERROR: " + error)
    if errors:
        return 1
    print("Markdown relative links: VALID")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
