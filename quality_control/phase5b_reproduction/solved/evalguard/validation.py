"""Structural and cross-reference validation for evaluation snapshots."""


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
    manifests, policy_doc, run_doc, records, paths = raw
    datasets = {}
    for manifest in manifests:
        mapping(manifest, "manifest")
        key = identifier(manifest, "dataset_id"), identifier(manifest, "version")
        require(key not in datasets, "Duplicate dataset identity")
        samples = {}
        for sample in field(manifest, "samples", list):
            mapping(sample, "sample")
            sample_id = identifier(sample, "sample_id")
            field(sample, "prompt", str)
            require("reference_answer" in sample, "Missing reference_answer")
            field(sample, "context", dict)
            field(sample, "metadata", dict)
            require(sample_id not in samples, "Duplicate sample ID")
            samples[sample_id] = sample
        datasets[key] = samples
    mapping(policy_doc, "policies registry")
    policies = {}
    for policy in field(policy_doc, "policies", list):
        mapping(policy, "policy")
        key = identifier(policy, "policy_id"), identifier(policy, "version")
        require(key not in policies, "Duplicate policy identity")
        policies[key] = policy
    mapping(run_doc, "runs registry")
    runs = {}
    for run in field(run_doc, "runs", list):
        mapping(run, "run")
        for name in ("run_id", "model_id", "dataset_id", "dataset_version",
                     "policy_id", "policy_version"):
            identifier(run, name)
        require((run["dataset_id"], run["dataset_version"]) in datasets,
                "Unknown run dataset")
        require((run["policy_id"], run["policy_version"]) in policies,
                "Unknown run policy")
        require(run["run_id"] not in runs, "Duplicate run ID")
        runs[run["run_id"]] = run
    for row in records:
        mapping(row, "result")
        run_id = identifier(row, "run_id")
        sample_id = identifier(row, "sample_id")
        require(run_id in runs, "Unknown result run")
        run = runs[run_id]
        require(sample_id in datasets[run["dataset_id"], run["dataset_version"]],
                "Unknown result sample")
        attempt = field(row, "attempt", int)
        require(type(attempt) is int and attempt > 0, "Attempt must be a positive integer")
        status = field(row, "status", str)
        require(status in ("completed", "infrastructure_error", "pending"),
                "Unknown result status")
        require("score" in row, "Missing score")
        if status == "completed":
            require(type(row["score"]) is int and row["score"] in (0, 1),
                    "Completed score must be 0 or 1")
        else:
            require(row["score"] is None, "Incomplete score must be null")
    return datasets, runs, records, paths
