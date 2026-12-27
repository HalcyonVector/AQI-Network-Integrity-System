"""Folders the dashboard reads from and writes to."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROC_DIR = PROJECT_ROOT / "data" / "processed"
OUT_PATH = PROJECT_ROOT / "dashboard" / "index.html"
LOGS_DIR = PROJECT_ROOT / "logs"
REPO_URL = "https://github.com/HalcyonVector/AQI-Network-Integrity-System"
GITHUB_URL = "https://github.com/HalcyonVector"
