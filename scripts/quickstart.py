"""Set up a project virtual environment on request and check local samples."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def supported(python):
    return subprocess.run([python, "-I", "-c", "import sys; sys.exit(sys.version_info < (3, 12))"],
                          cwd=ROOT).returncode == 0


def environment(install):
    folder = ROOT / ".venv"
    python = folder / "bin/python"
    if folder.is_symlink():
        raise ValueError("Use a local .venv directory or follow the manual setup guide.")
    if not folder.exists():
        if not install:
            raise ValueError("Missing .venv. For first setup run python3 scripts/quickstart.py --install")
        candidates = (sys.executable, *(shutil.which("python3." + str(n)) for n in (15, 14, 13, 12)))
        base = next((path for path in candidates if path and supported(path)), None)
        if not base:
            raise ValueError("Run this command with Python 3.12 or later.")
        folder.mkdir()
        created = folder.stat()
        try:
            subprocess.run([base, "-I", "-m", "venv", folder], cwd=ROOT, check=True)
        except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
            if folder.exists() and os.path.samestat(created, folder.lstat()):
                shutil.rmtree(folder)
            raise
    if not python.is_file() or not (folder / "pyvenv.cfg").is_file() or not supported(python):
        raise ValueError("Existing .venv needs Python 3.12 or later. See the manual setup guide.")
    probe = ("import sys; from pathlib import Path; "
             "sys.exit(sys.prefix == sys.base_prefix or Path(sys.prefix).resolve() != Path('.venv').resolve())")
    subprocess.run([python, "-I", "-c", probe], cwd=ROOT, check=True)
    try:
        subprocess.run([python, "-I", "-c", "import pip"], cwd=ROOT,
                       stderr=subprocess.DEVNULL, check=True)
    except subprocess.CalledProcessError as exc:
        raise ValueError("This shortcut needs pip in .venv. Check .venv/bin/python -m ensurepip "
                         "or use your environment manager.") from exc
    if install:
        subprocess.run([python, "-I", "-m", "pip", "--require-virtualenv", "install",
                        "-r", "requirements-dev.txt"], cwd=ROOT, check=True)
    return python


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true",
                        help="Create .venv if absent and install project dependencies using pip.")
    args = parser.parse_args(argv)
    try:
        python = environment(args.install)
        subprocess.run([python, "-I", "-m", "pip", "--disable-pip-version-check", "check"],
                       cwd=ROOT, check=True)
        subprocess.run([python, "-I", "-B", "-u", "scripts/check_samples.py"], cwd=ROOT, check=True)
        print("Next: source .venv/bin/activate")
        print("Then: python scripts/skill_workflow.py inspect --spec examples/openapi/orders.yaml")
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, subprocess.CalledProcessError):
        print("Setup or checks failed. See docs/user-guide/installation.md for manual steps.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
