"""Aggregate selected result scores into the report metrics."""


def rounded_fraction(value):
    if value is None:
        return None
    return round(value, 8) + 0.0


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def standalone(run_id, samples, scores):
    return dict(run_id=run_id, dataset_samples=len(samples), valid_samples=len(scores),
                accuracy=rounded_fraction(ratio(sum(scores.values()), len(scores))),
                completion_coverage=rounded_fraction(ratio(len(scores), len(samples))))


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
    if not count:
        status = "no_overlap"
    elif count >= min_pairs and min(left_coverage, right_coverage) >= min_coverage:
        status = "comparable"
    else:
        status = "insufficient_overlap"
    both_pass = transitions["both_pass"]
    improved, regressed = transitions["improved"], transitions["regressed"]
    return dict(status=status, union_samples=union_size, paired_samples=count,
                baseline_accuracy=rounded_fraction(ratio(both_pass + regressed, count)),
                candidate_accuracy=rounded_fraction(ratio(both_pass + improved, count)),
                accuracy_delta=rounded_fraction(ratio(improved - regressed, count)),
                baseline_coverage=rounded_fraction(left_coverage),
                candidate_coverage=rounded_fraction(right_coverage),
                min_pairs=min_pairs, min_coverage=min_coverage, transitions=transitions,
                paired_sample_ids=paired)
