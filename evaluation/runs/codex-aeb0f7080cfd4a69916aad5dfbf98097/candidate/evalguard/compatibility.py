"""Join run samples and account for comparison exclusions."""

import json


def canonical_content(sample):
    content = {key: sample[key] for key in ("prompt", "reference_answer", "context")}
    return json.dumps(content, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def policy_matches(left, right):
    return (left["policy_id"], left["policy_version"]) == (
        right["policy_id"], right["policy_version"])


def pair_samples(left, right, left_run, right_run, left_scores, right_scores):
    exclusions = dict(absent_from_baseline=0, absent_from_candidate=0,
                      content_mismatch=0, policy_mismatch=0, missing_valid_result=0)
    sample_ids = left.keys() | right.keys()
    same_policy = policy_matches(left_run, right_run)
    paired = []
    for sample_id in sample_ids:
        if sample_id not in left:
            exclusions["absent_from_baseline"] += 1
        elif sample_id not in right:
            exclusions["absent_from_candidate"] += 1
        elif left is not right and (
            canonical_content(left[sample_id]) != canonical_content(right[sample_id])
        ):
            exclusions["content_mismatch"] += 1
        elif not same_policy:
            exclusions["policy_mismatch"] += 1
        elif sample_id not in left_scores or sample_id not in right_scores:
            exclusions["missing_valid_result"] += 1
        else:
            paired.append(sample_id)
    return sorted(paired), exclusions, len(sample_ids)
