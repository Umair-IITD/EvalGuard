"""Read local evaluation snapshots without changing their contents."""

import json
import math
from pathlib import Path


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def finite_values(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Nonfinite JSON number")
    if isinstance(value, dict):
        for item in value.values():
            finite_values(item)
    elif isinstance(value, list):
        for item in value:
            finite_values(item)
    return value


def parse(text):
    return finite_values(json.loads(text, object_pairs_hook=object_pairs))


def load(data_dir):
    directory = Path(data_dir).resolve()
    manifests = sorted((directory / "datasets").glob("*.json"))
    paths = manifests + [directory / name for name in
                         ("policies.json", "runs.json", "results.jsonl")]
    if not manifests:
        raise ValueError("No dataset manifests found")
    documents = [parse(p.read_text(encoding="utf-8")) for p in paths[:-1]]
    records = []
    for number, line in enumerate(paths[-1].read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                records.append(parse(line))
            except ValueError as error:
                raise ValueError(f"results.jsonl line {number}: {error}") from error
    return documents[:-2], documents[-2], documents[-1], records, paths
