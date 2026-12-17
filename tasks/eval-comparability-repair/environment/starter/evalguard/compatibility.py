"""Join run samples and account for comparison exclusions."""


def content_matches(left, right):
    return left["sample_id"] == right["sample_id"]


def policy_matches(left, right):
    return left["policy_id"] == right["policy_id"]


def pair_samples(left, right, left_run, right_run, left_scores, right_scores):
    exclusions = dict(absent_from_baseline=0, absent_from_candidate=0,
                      content_mismatch=0, policy_mismatch=0, missing_valid_result=0)
    sample_ids = list(dict.fromkeys([*left, *right]))
    paired = []
    for sample_id in sample_ids:
        if sample_id not in left:
            exclusions["absent_from_baseline"] += 1
            continue
        if sample_id not in right:
            exclusions["absent_from_candidate"] += 1
            continue
        content_ok = content_matches(left[sample_id], right[sample_id])
        policy_ok = policy_matches(left_run, right_run)
        complete = sample_id in left_scores and sample_id in right_scores
        exclusions["content_mismatch"] += int(not content_ok)
        exclusions["policy_mismatch"] += int(not policy_ok)
        exclusions["missing_valid_result"] += int(not complete)
        if content_ok and policy_ok and complete:
            paired.append(sample_id)
    return paired, exclusions, len(sample_ids)
