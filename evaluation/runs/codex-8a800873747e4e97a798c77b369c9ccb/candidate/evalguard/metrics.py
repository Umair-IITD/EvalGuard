"""Aggregate selected result scores into the report metrics."""


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def round_fraction(value):
    if value is None:
        return None
    return round(value, 8) or 0.0


def standalone(run_id, samples, scores):
    return dict(run_id=run_id, dataset_samples=len(samples), valid_samples=len(scores),
                accuracy=round_fraction(ratio(sum(scores.values()), len(scores))),
                completion_coverage=round_fraction(ratio(len(scores), len(samples))))


def comparison(left, right, left_scores, right_scores, paired, union_size,
               min_pairs, min_coverage):
    count = len(paired)
    left_coverage = ratio(count, left["dataset_samples"])
    right_coverage = ratio(count, right["dataset_samples"])
    transitions = dict(both_pass=0, both_fail=0, improved=0, regressed=0)
    names = {(1, 1): "both_pass", (0, 0): "both_fail",
             (0, 1): "improved", (1, 0): "regressed"}
    for sample_id in paired:
        transitions[names[left_scores[sample_id], right_scores[sample_id]]] += 1
    status = "no_overlap" if not count else (
        "comparable" if count >= min_pairs and left_coverage >= min_coverage
        and right_coverage >= min_coverage else "insufficient_overlap")
    return dict(status=status, union_samples=union_size, paired_samples=count,
                baseline_accuracy=round_fraction(ratio(
                    transitions["both_pass"] + transitions["regressed"], count)),
                candidate_accuracy=round_fraction(ratio(
                    transitions["both_pass"] + transitions["improved"], count)),
                accuracy_delta=round_fraction(ratio(
                    transitions["improved"] - transitions["regressed"], count)),
                baseline_coverage=round_fraction(left_coverage),
                candidate_coverage=round_fraction(right_coverage),
                min_pairs=min_pairs, min_coverage=min_coverage, transitions=transitions,
                paired_sample_ids=paired)
