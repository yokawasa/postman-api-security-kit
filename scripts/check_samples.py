"""Check bundled examples without contacting an API or starting an agent."""
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
GROUPS = {
    "Policy and draft checks": "test_skill_workflow.py",
    "Synthetic read examples": "test_read_patterns.py",
    "Coverage reports": "test_coverage_report.py",
}


def dependencies():
    try:
        from packaging.requirements import Requirement
    except ImportError as exc:
        raise ValueError("Missing packaging. Run python3 scripts/quickstart.py --install") from exc
    for line in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        req = Requirement(line)
        if req.url or req.marker or req.extras:
            raise ValueError("Only plain package requirements are supported")
        try:
            if version(req.name) in req.specifier:
                continue
        except PackageNotFoundError:
            pass
        raise ValueError(f"Need {req}. Run python3 scripts/quickstart.py --install")


def quality():
    sys.path.insert(0, str(ROOT / "scripts"))
    from check_skill import layout

    layout(ROOT)
    print("Skill files and Claude bridge OK. Client behavior has not been evaluated.")
    sys.path.insert(0, str(ROOT))
    if not GROUPS:
        raise ValueError("No sample groups configured")
    for title, pattern in GROUPS.items():
        print(f"Checking {title.lower()}...")
        suite = unittest.TestLoader().discover(str(ROOT / "tests"), pattern=pattern)
        result = unittest.TextTestRunner(verbosity=0).run(suite)
        if not result.testsRun or not result.wasSuccessful() or result.skipped:
            raise ValueError(f"{title} failed or incomplete. Check the test output.")
        print(f"{title} OK ({result.testsRun} tests)")
    print("Offline checks passed. No API calls, Postman runs or agent sessions.")


if __name__ == "__main__":
    try:
        dependencies()
        quality()
    except (ValueError, OSError, RuntimeError) as error:
        sys.exit(f"Offline check failed: {error}")
