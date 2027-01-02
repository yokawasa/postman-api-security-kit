"""Run the exact owner-only tutorial draft against a disposable loopback API."""
import argparse
from pathlib import Path
import shutil
import sys
import tempfile
import threading

from prepare import prepare
from server import create_server
from run_security_tests import execute, format_execution_summary


def run(folder: Path) -> int:
    if not shutil.which("postman"):
        raise ValueError("Install Postman CLI before running the local demo.")
    work = Path(tempfile.mkdtemp(prefix="order-demo-"))
    print(f"Demo output: {work}", flush=True)
    with create_server("secure", port=0, hide_order=True) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            prepare(server.server_port, work / "package", order_draft=folder)
            code, report = execute(work / "package", work / "results", demo_local=True)
        finally:
            server.shutdown()
            worker.join()
    print(format_execution_summary(report))
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Reviewed step 3 draft directory")
    try:
        sys.exit(run(parser.parse_args().folder))
    except (OSError, ValueError) as exc:
        sys.exit(f"Demo stopped: {exc}")
