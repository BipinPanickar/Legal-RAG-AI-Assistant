"""Explicit local paths. Do not export credentials to the process environment."""

import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
LOCAL_ENV = dotenv_values(ROOT / ".env", interpolate=False)


def setting(name, default=""):
    return os.environ.get(name, LOCAL_ENV.get(name) or default).strip()


MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
VECTOR_PATH = ROOT / "legal_ai" / "faiss_index" / "sections.npz"
DATASET = ROOT / "legal_ai" / "assistant" / "data" / "legal_dataset.csv"
GROQ_MODEL = setting("GROQ_MODEL", "openai/gpt-oss-20b")
