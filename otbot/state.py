from __future__ import annotations

import json
from pathlib import Path

STATE_NAME = "otbot-state.json"


def state_path(folder: Path) -> Path:
    return folder / STATE_NAME


def write_state(folder: Path, payload: dict) -> Path:
    path = state_path(folder)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def read_state(folder: Path) -> dict:
    path = state_path(folder)
    if not path.exists():
        raise SystemExit(f"אין קובץ מצב בתיקייה {folder}. קודם מריצים prepare.")
    return json.loads(path.read_text(encoding="utf-8"))
