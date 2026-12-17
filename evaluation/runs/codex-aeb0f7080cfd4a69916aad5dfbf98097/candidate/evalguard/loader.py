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


def reject_nonfinite(number):
    raise ValueError(f"Nonfinite JSON number: {number}")


def finite_float(number):
    value = float(number)
    if not math.isfinite(value):
        reject_nonfinite(number)
    return value


def parse(text):
    return json.loads(text, object_pairs_hook=object_pairs, parse_float=finite_float,
                      parse_constant=reject_nonfinite)


def read_document(path):
    try:
        return parse(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def read_results(path):
    with path.open(encoding="utf-8", newline="\n") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield parse(line)
                except ValueError as error:
                    raise ValueError(f"{path.name} line {number}: {error}") from error


def load(data_dir):
    directory = Path(data_dir)
    manifests = sorted((directory / "datasets").glob("*.json"))
    if not manifests:
        raise ValueError("No dataset manifests found")
    policies, runs, results = (directory / name for name in
                               ("policies.json", "runs.json", "results.jsonl"))
    return (map(read_document, manifests), read_document(policies), read_document(runs),
            read_results(results), [*manifests, policies, runs, results])
