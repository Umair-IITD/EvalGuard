"""Serialize reports and replace destinations only after successful comparison."""

import json
import os
import tempfile
from pathlib import Path


def check_destination(output, inputs):
    try:
        destination = Path(output).resolve()
    except RuntimeError as error:
        raise ValueError(f"Cannot resolve output path: {error}") from error
    for source in inputs:
        if destination == source.resolve() or (
                destination.exists() and source.exists() and destination.samefile(source)):
            raise ValueError("Output cannot replace an input file")
    return destination


def write(output, value):
    payload = json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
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
