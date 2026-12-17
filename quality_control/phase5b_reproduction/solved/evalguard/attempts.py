"""Reduce result deliveries into sample scores and delivery statistics."""

from collections import defaultdict


def reconcile(records, run_ids):
    groups = defaultdict(list)
    for row in records:
        if row["run_id"] in run_ids:
            groups[row["run_id"], row["sample_id"], row["attempt"]].append(row)
    diagnostics = dict(duplicate_records=0, conflicting_attempts=0,
                       infrastructure_error_attempts=0, pending_attempts=0)
    completions = {}
    for (run_id, sample_id, attempt), rows in groups.items():
        outcomes = {(row["status"], row["score"]) for row in rows}
        diagnostics["duplicate_records"] += len(rows) - len(outcomes)
        conflict = len(outcomes) > 1
        diagnostics["conflicting_attempts"] += int(conflict)
        if conflict:
            continue
        row = rows[0]
        if not conflict and row["status"] == "infrastructure_error":
            diagnostics["infrastructure_error_attempts"] += 1
        if not conflict and row["status"] == "pending":
            diagnostics["pending_attempts"] += 1
        if row["status"] == "completed":
            key = run_id, sample_id
            if key not in completions or attempt < completions[key][0]:
                completions[key] = attempt, row["score"]
    scores = {run_id: {} for run_id in run_ids}
    for (run_id, sample_id), (_, score) in completions.items():
        scores[run_id][sample_id] = score
    return scores, diagnostics
