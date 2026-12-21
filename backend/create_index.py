"""Compatibility entry point. Rebuild the single Django section index."""

from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    raise SystemExit(
        subprocess.call(
            [sys.executable, str(root / "legal_ai" / "manage.py"), "rebuild_index", *sys.argv[1:]],
            cwd=root,
        )
    )
