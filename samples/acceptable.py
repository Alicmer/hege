"""Load a JSON config object from disk."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    try:
        raw = config_path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"config not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {config_path}") from exc
    except OSError as exc:
        raise OSError(f"could not read config: {config_path}") from exc
    if not isinstance(data, dict):
        raise ValueError("config root must be an object")
    return data
