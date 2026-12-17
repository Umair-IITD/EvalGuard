"""Reduce result deliveries into sample scores and delivery statistics."""

from collections import defaultdict


def reconcile(records, run_ids):
    scores = {run_id: {} for run_id in run_ids}
    outcomes_by_attempt = defaultdict(set)
    diagnostics = dict(duplicate_records=0, conflicting_attempts=0,
                       infrastructure_error_attempts=0, pending_attempts=0)
    for row in records:
        if row["run_id"] not in scores:
            continue
        outcomes = outcomes_by_attempt[row["run_id"], row["sample_id"], row["attempt"]]
        outcome = row["status"], row["score"]
        if outcome in outcomes:
            diagnostics["duplicate_records"] += 1
        else:
            outcomes.add(outcome)

    completions = {}
    for (run_id, sample_id, attempt), outcomes in outcomes_by_attempt.items():
        if len(outcomes) > 1:
            diagnostics["conflicting_attempts"] += 1
            continue
        (status, score), = outcomes
        if status == "completed":
            key = run_id, sample_id
            if key not in completions or attempt < completions[key][0]:
                completions[key] = attempt, score
        else:
            diagnostics[f"{status}_attempts"] += 1
    for (run_id, sample_id), (_, score) in completions.items():
        scores[run_id][sample_id] = score
    return scores, diagnostics
