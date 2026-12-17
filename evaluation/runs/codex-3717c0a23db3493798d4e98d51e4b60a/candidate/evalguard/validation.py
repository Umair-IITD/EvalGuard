"""Structural and cross-reference validation for evaluation snapshots."""

from .compatibility import content_fingerprint


def require(condition, message):
    if not condition:
        raise ValueError(message)


def mapping(value, label):
    require(isinstance(value, dict), f"{label} must be an object")
    return value


def field(obj, name, kind):
    require(name in obj and isinstance(obj[name], kind), f"Invalid or missing {name}")
    return obj[name]


def identifier(obj, name):
    value = field(obj, name, str)
    require(bool(value), f"Empty {name}")
    return value


def validate(raw):
    manifests, policy_doc, run_doc, results, paths = raw
    datasets = {}
    for manifest in manifests:
        mapping(manifest, "manifest")
        key = identifier(manifest, "dataset_id"), identifier(manifest, "version")
        require(key not in datasets, f"Duplicate dataset manifest {key!r}")
        samples = {}
        for sample in field(manifest, "samples", list):
            mapping(sample, "sample")
            sample_id = identifier(sample, "sample_id")
            require(sample_id not in samples, f"Duplicate sample ID {sample_id!r} in {key!r}")
            field(sample, "prompt", str)
            require("reference_answer" in sample, "Missing reference_answer")
            field(sample, "context", dict)
            field(sample, "metadata", dict)
            samples[sample_id] = content_fingerprint(sample)
        datasets[key] = samples
    mapping(policy_doc, "policies registry")
    policies = set()
    for policy in field(policy_doc, "policies", list):
        mapping(policy, "policy")
        key = identifier(policy, "policy_id"), identifier(policy, "version")
        require(key not in policies, f"Duplicate policy {key!r}")
        policies.add(key)
    mapping(run_doc, "runs registry")
    runs = {}
    for run in field(run_doc, "runs", list):
        mapping(run, "run")
        for name in ("run_id", "model_id", "dataset_id", "dataset_version",
                     "policy_id", "policy_version"):
            identifier(run, name)
        run_id = run["run_id"]
        require(run_id not in runs, f"Duplicate run ID {run_id!r}")
        require((run["dataset_id"], run["dataset_version"]) in datasets,
                "Unknown run dataset")
        require((run["policy_id"], run["policy_version"]) in policies,
                "Unknown run policy")
        runs[run_id] = run
    return datasets, runs, validate_results(results, runs, datasets), paths


def validate_results(results, runs, datasets):
    for number, row in results:
        try:
            yield validate_result(row, runs, datasets)
        except ValueError as error:
            raise ValueError(f"results.jsonl line {number}: {error}") from error


def validate_result(row, runs, datasets):
    mapping(row, "result")
    run_id = identifier(row, "run_id")
    sample_id = identifier(row, "sample_id")
    require(run_id in runs, f"Unknown result run {run_id!r}")
    run = runs[run_id]
    require(sample_id in datasets[run["dataset_id"], run["dataset_version"]],
            f"Unknown result sample {sample_id!r} in run {run_id!r}")
    attempt = field(row, "attempt", int)
    require(type(attempt) is int and attempt > 0, "Attempt must be a positive integer")
    status = field(row, "status", str)
    require(status in ("completed", "infrastructure_error", "pending"), "Unknown result status")
    require("score" in row, "Missing score")
    score = row["score"]
    if status == "completed":
        require(type(score) is int and score in (0, 1), "Completed score must be integer 0 or 1")
    else:
        require(score is None, "Incomplete score must be null")
    return run_id, sample_id, attempt, status, score
