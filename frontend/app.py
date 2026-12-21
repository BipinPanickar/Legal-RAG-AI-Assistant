"""Compatibility entry point. The dashboard and API now use one Django server."""

from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    raise SystemExit(
        subprocess.call(
            [
                sys.executable,
                str(root / "legal_ai" / "manage.py"),
                "runserver",
                "--noreload",
                *sys.argv[1:],
            ],
            cwd=root,
        )
    )
