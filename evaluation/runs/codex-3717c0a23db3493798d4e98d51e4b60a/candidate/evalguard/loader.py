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


def reject_constant(token):
    raise ValueError(f"Nonfinite JSON number: {token}")


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        reject_constant(token)
    return value


def parse(text):
    return json.loads(text, object_pairs_hook=object_pairs,
                      parse_constant=reject_constant, parse_float=finite_float)


def read_document(path):
    try:
        return parse(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path}: {error}") from error


def read_results(path):
    with path.open(encoding="utf-8", newline="\n") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield number, parse(line)
                except (ValueError, RecursionError) as error:
                    raise ValueError(f"{path} line {number}: {error}") from error


def load(data_dir):
    directory = Path(data_dir).resolve()
    manifests = sorted((directory / "datasets").glob("*.json"))
    paths = manifests + [directory / name for name in
                         ("policies.json", "runs.json", "results.jsonl")]
    if not manifests:
        raise ValueError("No dataset manifests found")
    return (map(read_document, manifests), read_document(paths[-3]),
            read_document(paths[-2]), read_results(paths[-1]), paths)
