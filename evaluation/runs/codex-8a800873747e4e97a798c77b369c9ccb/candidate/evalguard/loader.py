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


def finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Nonfinite JSON number")
    return value


def parse(text):
    return json.loads(text, object_pairs_hook=object_pairs,
                      parse_float=finite_float, parse_constant=finite_float)


def read_document(path):
    try:
        return parse(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def read_records(path):
    with path.open(encoding="utf-8", newline="\n") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield number, parse(line)
                except ValueError as error:
                    raise ValueError(f"{path} line {number}: {error}") from error


def load(data_dir):
    directory = Path(data_dir).resolve()
    manifests = sorted((directory / "datasets").glob("*.json"))
    if not manifests:
        raise ValueError("No dataset manifests found")
    policies = directory / "policies.json"
    runs = directory / "runs.json"
    results = directory / "results.jsonl"
    documents = (read_document(path) for path in manifests)
    return (documents, read_document(policies), read_document(runs),
            read_records(results), [*manifests, policies, runs, results])
