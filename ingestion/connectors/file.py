"""File connector: reads a local JSON or CSV file as records, unchanged."""
import csv
import json
from collections.abc import Iterator
from pathlib import Path


def extract(cfg: dict, since: str | None = None) -> Iterator[dict]:
    path = Path(cfg["path"])
    suffix = path.suffix.lower()
    if suffix == ".json":
        with path.open(encoding="utf-8") as f:
            yield from json.load(f)
    elif suffix == ".csv":
        with path.open(encoding="utf-8", newline="") as f:
            yield from csv.DictReader(f)
    else:
        raise ValueError(f"Unsupported file type: {suffix}")