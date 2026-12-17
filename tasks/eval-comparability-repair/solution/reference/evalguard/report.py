"""Serialize reports and replace destinations only after successful comparison."""

import json
import os
import tempfile
from pathlib import Path


def rounded(value):
    if isinstance(value, float):
        result = round(value, 8)
        return 0.0 if result == 0 else result
    if isinstance(value, dict):
        return {key: rounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [rounded(item) for item in value]
    return value


def check_destination(output, inputs):
    destination = Path(output).resolve()
    for source in inputs:
        if destination == source.resolve() or (
                destination.exists() and source.exists() and destination.samefile(source)):
            raise ValueError("Output cannot replace an input file")
    return destination


def write(output, value):
    result = rounded(value)
    result["comparison"]["min_coverage"] = value["comparison"]["min_coverage"]
    payload = json.dumps(result, sort_keys=True, indent=2,
                         ensure_ascii=False, allow_nan=False) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=output.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
        os.replace(temporary, output)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
