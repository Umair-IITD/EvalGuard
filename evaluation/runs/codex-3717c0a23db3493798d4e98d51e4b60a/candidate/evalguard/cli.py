"""Command-line entry point for comparing explicitly selected runs."""

import argparse
import sys
from decimal import Decimal, InvalidOperation

from .attempts import reconcile
from .compatibility import pair_samples
from .loader import load
from .metrics import comparison, standalone
from .report import check_destination, write
from .validation import require, validate


def coverage_threshold(text):
    try:
        value = Decimal(text)
        threshold = float(text)
    except (InvalidOperation, ValueError) as error:
        raise argparse.ArgumentTypeError("min-coverage must be a number") from error
    if not value.is_finite() or not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("min-coverage must be finite and between 0 and 1")
    return threshold


def main(argv=None):
    parser = argparse.ArgumentParser(prog="evalguard", description="Compare evaluation runs offline")
    commands = parser.add_subparsers(dest="command", required=True)
    compare = commands.add_parser("compare", help="Write a run comparison report")
    for name in ("baseline", "candidate", "data-dir", "output"):
        compare.add_argument(f"--{name}", required=True)
    compare.add_argument("--min-pairs", type=int, default=10)
    compare.add_argument("--min-coverage", type=coverage_threshold, default=0.50)
    args = parser.parse_args(argv)
    try:
        require(args.min_pairs >= 0, "min-pairs must be nonnegative")
        datasets, runs, records, paths = validate(load(args.data_dir))
        require(args.baseline != args.candidate, "Select two distinct runs")
        require(args.baseline in runs and args.candidate in runs, "Unknown selected run")
        left_run, right_run = runs[args.baseline], runs[args.candidate]
        require(left_run["dataset_id"] == right_run["dataset_id"], "Different dataset families")
        left_samples = datasets[left_run["dataset_id"], left_run["dataset_version"]]
        right_samples = datasets[right_run["dataset_id"], right_run["dataset_version"]]
        scores, diagnostics = reconcile(records, (args.baseline, args.candidate))
        left_scores, right_scores = scores[args.baseline], scores[args.candidate]
        paired, exclusions, union_size = pair_samples(
            left_samples, right_samples, left_run, right_run, left_scores, right_scores)
        left = standalone(args.baseline, left_samples, left_scores)
        right = standalone(args.candidate, right_samples, right_scores)
        result = dict(schema_version="1.0", baseline=left, candidate=right,
                      comparison=comparison(left, right, left_scores, right_scores, paired,
                                            union_size, args.min_pairs, args.min_coverage),
                      exclusions=exclusions, diagnostics=diagnostics)
        write(check_destination(args.output, paths), result)
        return 0
    except (ValueError, OSError, RuntimeError) as error:
        print(f"evalguard: {error}", file=sys.stderr)
        return 2
