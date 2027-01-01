#!/usr/bin/env python3
"""Save a new offline review from explicit policy answers. Never run tests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

import yaml

from authorization_matrix import markdown, matrix
from plan_applicability import parse_yaml
from skill_workflow import propose, read_answers, readiness

ROOT = Path(__file__).resolve().parents[1]


def save_review(spec, answers, workspace):
    profile = propose(spec, answers, ROOT)
    workspace.mkdir(mode=0o700, exist_ok=True)
    if workspace.is_symlink():
        raise ValueError("Choose a local directory")
    folder = Path(tempfile.mkdtemp(prefix="draft-", dir=workspace))
    try:
        def save(name, text):
            with (folder / name).open("x", encoding="utf-8") as stream:
                stream.write(text)

        save("answers.json", json.dumps(answers, ensure_ascii=False, indent=2) + "\n")
        save("security-profile.yaml", yaml.safe_dump(profile, allow_unicode=True, sort_keys=False))
        saved = parse_yaml(folder / "security-profile.yaml")
        if saved != profile or saved["bindings"][0]["allowed_statuses"] != answers["denial_statuses"]:
            raise ValueError("Draft differs from policy")
        # Both reports use the validated on-disk draft, including its proposed binding.
        report = readiness(spec, ROOT, saved)
        details = report["profile"]
        save("authorization-matrix.md", markdown(matrix(spec, saved)) + "\n")
        lines = ["# Draft review", "", "Valid proposal. No Collection was saved and no tests ran.",
                 "", "## Binding status", ""]
        lines.extend(f"- {key} = {value}" for key, value in details["counts"].items())
        lines.extend(["", "## Missing prerequisites", ""])
        lines.extend(f"- `{item}`" for item in details["missing"])
        unbound = [report["candidates"][i]["operation"] for i in details["unbound_candidate_indices"]]
        if unbound:
            lines.extend(["", "## Operations without a matching binding", ""])
            lines.extend(f"- `{op['method']} {op['path']}`" for op in unbound)
        lines.extend(["", "## Next steps", ""])
        lines.extend("- " + step for step in report["next_steps"])
        save("readiness-report.md", "\n".join(lines) + "\n")
        return {"folder": str(folder.resolve()), "files": sorted(p.name for p in folder.iterdir()),
                "valid": True, "counts": details["counts"], "missing": details["missing"],
                "test_id": saved["bindings"][0]["test_id"], "allowed_statuses": answers["denial_statuses"],
                "execution": "not_run"}
    except BaseException:
        shutil.rmtree(folder)
        raise


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"Supply {option_string} once")
        setattr(namespace, self.dest, values)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.register("action", None, Once)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--answers", type=Path, help="Reuse a saved answers file instead of policy flags")
    parser.add_argument("--path", help="Exact GET path from inspect")
    parser.add_argument("--policy", choices=("owner_only", "tenant_shared_cross_denied"))
    parser.add_argument("--owner", nargs=2, metavar=("ROLE", "TENANT"))
    parser.add_argument("--peer", nargs=2, metavar=("ROLE", "TENANT"))
    parser.add_argument("--deny", nargs="+", type=int, choices=(403, 404))
    args = parser.parse_args(argv)
    flags = (args.path, args.policy, args.owner, args.peer, args.deny)
    if args.answers and any(flag is not None for flag in flags):
        parser.error("Use --answers or policy flags separately")
    if not args.answers and not all(flags):
        parser.error("Supply --answers or all of --path, --policy, --owner, --peer and --deny")
    try:
        answers = read_answers(args.answers) if args.answers else {
            "operation": {"method": "GET", "path": args.path},
            "policy": args.policy,
            "owner": {"role": args.owner[0], "tenant": args.owner[1]},
            "peer": {"role": args.peer[0], "tenant": args.peer[1]},
            "denial_statuses": args.deny,
        }
        result = save_review(parse_yaml(args.spec), answers, Path(".postman-security"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError, yaml.YAMLError):
        print("Could not save draft. Check the spec, explicit policy answers and .postman-security directory.",
              file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
