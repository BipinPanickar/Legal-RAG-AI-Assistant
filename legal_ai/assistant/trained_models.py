"""Compatibility entry point. Training now runs in memory. Report held-out scores without overwriting old models."""

from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    raise SystemExit(
        subprocess.call(
            [
                sys.executable,
                str(root / "legal_ai" / "manage.py"),
                "evaluate_topics",
                *sys.argv[1:],
            ],
            cwd=root,
        )
    )
