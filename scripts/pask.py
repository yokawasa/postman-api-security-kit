"""Inspect local OpenAPI files and check Security Profile readiness offline."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = "python scripts/pask.py inspect --spec examples/openapi/orders.yaml"


def failure(machine, code, message, action):
    error = {"error": code, "message": message, "next_steps": [action]}
    print(json.dumps(error) if machine else f"{message}\nNext: {action}", file=sys.stderr)
    return 2


class UsageError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def register(commands):
    for name, help_text in [
        ("init", "Track a local spec in a new private project."),
        ("status", "Resume and check for changed inputs."),
        ("draft", "Draft one read interactively or from agent answers."),
        ("review", "Preview and save a policy decision in a new copy."),
    ]:
        parser = commands.add_parser(name, help=help_text, allow_abbrev=False)
        if name == "init":
            parser.add_argument("--spec", required=True, type=Path)
        if name == "draft":
            parser.add_argument("--shared-reader-role", help="Explicit same-tenant reader for tenant sharing")
            group = parser.add_mutually_exclusive_group()
            group.add_argument("--policy", choices=("tenant_list", "fields_detail", "fields_list", "admin_only"))
            group.add_argument("--answers", type=Path)
            group.add_argument("--inventory", action="store_true", help="Full inventory for manual YAML review")
        if name == "review":
            parser.add_argument("--index", type=int, default=0, help="Zero-based binding index")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, epilog="Try: " + EXAMPLE, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, summary in [
        ("inspect", "Find guided reads and open authorization questions."),
        ("readiness", "Check review and fixture gaps with an optional Security Profile."),
    ]:
        command = commands.add_parser(name, help=summary, description=summary, allow_abbrev=False)
        command.add_argument("--spec", type=Path, required=True, help="Local OpenAPI 3.0 or 3.1 file")
        if name == "readiness":
            command.add_argument("--profile", type=Path, help="Local Security Profile")
        command.add_argument("--json", action="store_true", help="Print a machine-readable report")
    register(commands)
    if not argv:
        parser.print_help()
        return 0
    try:
        args = parser.parse_args(argv)
    except UsageError:
        return failure("--json" in argv, "usage", "Invalid arguments.",
                       "Run python scripts/pask.py --help or try " + EXAMPLE)

    try:
        from plan_applicability import operations, parse_yaml
        from skill_workflow import inspect, readiness, readiness_text
        if args.command not in ("inspect", "readiness"):
            import project_review
    except ModuleNotFoundError:
        return failure(args.json, "dependencies", "Missing Python dependencies.",
                       "Follow docs/user-guide/installation.md and use .venv/bin/python.")

    if args.command not in ("inspect", "readiness"):
        from local_project import ProjectError
        try:
            return project_review.run(args)
        except ProjectError as exc:
            print(str(exc), file=sys.stderr)
        except (EOFError, KeyboardInterrupt):
            print("Cancelled.", file=sys.stderr)
        except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
            print("Check local files, operation, actor labels and exact statuses. Run status.", file=sys.stderr)
        return 2

    source = "spec"
    action = "Check YAML or JSON, OpenAPI 3.0/3.1 paths and local references."
    try:
        spec = parse_yaml(args.spec)
        if args.command == "inspect":
            report = inspect(spec, ROOT)
            report["next_steps"] = [
                "Who may read this resource? Record the rule and denial statuses in a Security Profile."
                if report["supported"] else
                "No guided read found. Review scope manually or try a GET with one identifier."
            ]
        else:
            profile = None
            if args.profile is not None:
                operations(spec)
                source = "profile"
                action = "Validate the Security Profile against the selected OpenAPI file."
                profile = parse_yaml(args.profile)
            report = readiness(spec, ROOT, profile)
    except (ValueError, RecursionError, OverflowError) as exc:
        # Parser messages can contain input fragments. Never echo them.
        if isinstance(exc.__cause__, OSError):
            return failure(args.json, "unreadable_" + source, f"Cannot read --{source}.",
                           "Check the local file path and read permissions. Quote paths with spaces.")
        return failure(args.json, "invalid_" + source, f"Invalid --{source} input.", action)
    except (KeyError, TypeError, AttributeError, IndexError, OSError):
        return failure(args.json, "analysis_failed", "Offline analysis failed.",
                       "Run python3 scripts/quickstart.py to check the checkout and dependencies.")

    if args.json:
        print(json.dumps(report, indent=2))
    elif args.command == "readiness":
        print(readiness_text(report))
    else:
        print("Guided reads (offline)")
        for item in report["candidates"]:
            op = item["operation"]
            print(f"  {op['method']} {json.dumps(op['path'])}  " + ", ".join(item["test_ids"]))
        print("Next:", report["next_steps"][0])
        print("Execution: not_authorized. No API calls performed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
