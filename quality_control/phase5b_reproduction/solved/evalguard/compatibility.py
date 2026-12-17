"""Join evaluation content and account for mutually exclusive exclusions."""

import json


def content_matches(left, right):
    def canonical(sample):
        content = {name: sample[name] for name in
                   ("prompt", "reference_answer", "context")}
        return json.dumps(content, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    return canonical(left) == canonical(right)


def policy_matches(left, right):
    return (left["policy_id"], left["policy_version"]) == (
        right["policy_id"], right["policy_version"])


def pair_samples(left, right, left_run, right_run, left_scores, right_scores):
    exclusions = dict(absent_from_baseline=0, absent_from_candidate=0,
                      content_mismatch=0, policy_mismatch=0, missing_valid_result=0)
    sample_ids = sorted(set(left) | set(right))
    paired = []
    policy_ok = policy_matches(left_run, right_run)
    for sample_id in sample_ids:
        if sample_id not in left:
            reason = "absent_from_baseline"
        elif sample_id not in right:
            reason = "absent_from_candidate"
        elif not content_matches(left[sample_id], right[sample_id]):
            reason = "content_mismatch"
        elif not policy_ok:
            reason = "policy_mismatch"
        elif sample_id not in left_scores or sample_id not in right_scores:
            reason = "missing_valid_result"
        else:
            paired.append(sample_id)
            continue
        exclusions[reason] += 1
    return paired, exclusions, len(sample_ids)
