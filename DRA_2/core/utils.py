from __future__ import annotations

import logging
from pathlib import Path
from typing import Any


def configure_logging(log_level: int = logging.INFO) -> None:
    logging.basicConfig(level=log_level, format="%(asctime)s - %(levelname)s - %(name)s - %(message)s")


def read_json_file(path: str | Path) -> Any:
    import json

    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)
