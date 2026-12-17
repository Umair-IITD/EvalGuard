"""Aggregate selected result scores into the report metrics."""


def fraction(numerator, denominator):
    if not denominator:
        return None
    return round(numerator / denominator, 8) or 0.0


def standalone(run_id, samples, scores):
    return dict(run_id=run_id, dataset_samples=len(samples), valid_samples=len(scores),
                accuracy=fraction(sum(scores.values()), len(scores)),
                completion_coverage=fraction(len(scores), len(samples)))


def comparison(left, right, left_scores, right_scores, paired, union_size,
               min_pairs, min_coverage):
    count = len(paired)
    left_size = left["dataset_samples"]
    right_size = right["dataset_samples"]
    transitions = dict(both_pass=0, both_fail=0, improved=0, regressed=0)
    names = {(1, 1): "both_pass", (0, 0): "both_fail",
             (0, 1): "improved", (1, 0): "regressed"}
    for sample_id in paired:
        transitions[names[left_scores[sample_id], right_scores[sample_id]]] += 1
    if not count:
        status = "no_overlap"
    elif count >= min_pairs and count / left_size >= min_coverage and count / right_size >= min_coverage:
        status = "comparable"
    else:
        status = "insufficient_overlap"
    baseline_passes = transitions["both_pass"] + transitions["regressed"]
    candidate_passes = transitions["both_pass"] + transitions["improved"]
    return dict(status=status, union_samples=union_size, paired_samples=count,
                baseline_accuracy=fraction(baseline_passes, count),
                candidate_accuracy=fraction(candidate_passes, count),
                accuracy_delta=fraction(candidate_passes - baseline_passes, count),
                baseline_coverage=fraction(count, left_size),
                candidate_coverage=fraction(count, right_size),
                min_pairs=min_pairs, min_coverage=min_coverage or 0.0, transitions=transitions,
                paired_sample_ids=paired)
