"""Reduce result deliveries into sample scores and delivery statistics."""

from collections import defaultdict


def reconcile(records, run_ids):
    groups = defaultdict(set)
    diagnostics = dict(duplicate_records=0, conflicting_attempts=0,
                       infrastructure_error_attempts=0, pending_attempts=0)
    for row in records:
        if row["run_id"] not in run_ids:
            continue
        outcomes = groups[row["run_id"], row["sample_id"], row["attempt"]]
        outcome = row["status"], row["score"]
        if outcome in outcomes:
            diagnostics["duplicate_records"] += 1
        outcomes.add(outcome)

    completions = {}
    for (run_id, sample_id, attempt), outcomes in groups.items():
        if len(outcomes) > 1:
            diagnostics["conflicting_attempts"] += 1
            continue
        (status, score), = outcomes
        if status == "infrastructure_error":
            diagnostics["infrastructure_error_attempts"] += 1
        elif status == "pending":
            diagnostics["pending_attempts"] += 1
        else:
            key = run_id, sample_id
            if key not in completions or attempt < completions[key][0]:
                completions[key] = attempt, score
    scores = {run_id: {} for run_id in run_ids}
    for (run_id, sample_id), (_, score) in completions.items():
        scores[run_id][sample_id] = score
    return scores, diagnostics
