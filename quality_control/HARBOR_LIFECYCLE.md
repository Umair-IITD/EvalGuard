# Authoritative execution path and Harbor boundary

The authoritative Phase 3 path is the trusted host Python verifier controlling disposable Docker candidate containers. Harbor 0.28.0 separate verifier mode is schema-compatible but its runtime authority separation and conventional artifact transfer are not proved. Do not treat a Harbor reward as equivalent to the validated host path or mount a Docker socket in a candidate.

Host requirements: Python 3, Docker with cached `evalguard-phase2:local`, and Bash for `tests/test.sh`. No downloads or provider calls are required. From repository root:

```bash
python -B scripts/trusted_grade.py --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence quality_control/phase3/baseline-new --timeout 30
python -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination quality_control/phase3/solved-1/evalguard --receipt quality_control/phase3/solved-1/apply.json
python -B scripts/trusted_grade.py --package quality_control/phase3/solved-1/evalguard --evidence quality_control/phase3/reference-new --timeout 30
```

Repeat with new `baseline-2`, `solved-2` and `reference-2` directories. The prepare command starts from the original image, injects the actual solution payload, sets the script executable, executes actual `solve.sh`, proves removal of a planted stale package file, and extracts only validated regular package files. It does not build a repaired image. `--case-filter` is for explicitly targeted diagnostic/mutation runs; those receipts do not establish a full-suite pass.

Each CLI initializes evidence `reward.txt` to 0 before setup. Only a nonempty suite with every case passed and no infrastructure errors writes 1. Results include exact image ID, package/verifier/runner hashes, execution observations and case failures. Host evidence/test directories are never mounted or copied into candidate containers. Reset means use a new evidence directory and a fresh disposable container per case; original evidence should be retained.

The runner validates package paths, regular file type, count and size while allowing additional modules/resources. Each candidate gets only that package and its current input fixture. Existing public data/package are removed before candidate execution; no future fixtures, expectations, verifier, reward, author repository, credentials, socket or host mounts enter the container. Runs use UID/GID1000, network none, one CPU, 512 MiB, 64 PIDs, dropped capabilities and no-new-privileges. Case runtime and captured output/report/tar sizes are bounded. After the container stops, the host independently copies input and output archives and validates regular files, names and sizes before hashing/reading. Candidate sidecar metadata is never authoritative. For trusted symlink alias setups, the host validates the exact archived link target and obtains target bytes from its independent input-directory capture; it never follows an arbitrary candidate output link. Input directories stay writable so preservation assertions observe actual behavior.

Docker/runtime/transfer/cleanup failures are infrastructure failures, not successful behavior. Candidate timeout, excessive stdout, missing report, unsafe output, wrong exit/report and modified inputs cannot produce a pass. The host never imports candidate code or executes candidate output. Tests import only host-owned verifier modules. Container cleanup is unconditional.

The pinned starter image contains only public application files. Installed Harbor lifecycle findings remain in HARBOR_SCHEMA.md. No full Harbor trial or independent model trial is claimed by this documentation. Actual gate outcomes belong in PHASE3_VALIDATION.md and raw per-run receipts.

The runner bounds time, memory, process count and captured bytes, but does not claim a Docker writable-layer disk quota. Host Docker storage remains an operational resource limitation. Every execution receipt includes inspected runtime user, image, mounts, network mode, capabilities, security options, CPU, memory and process limit.

Installed Harbor 0.28.0 source inspection (read-only, no trial) confirms the lifecycle:

- `harbor/agents/oracle.py` lines 94–125 select the configured solution directory, upload it to `/solution`, locate the OS-compatible solve script and chmod it as root. The script execution itself uses the environment default user and scoped solution environment.
- `harbor/verifier/verifier.py` lines 167–226 remove stale reward files as root and upload selected tests to `/tests`; lines 260–273 chmod the script as root and execute it as the effective verifier default user. It collects verifier logs and parses reward JSON/text afterward. This behavior does not prove that untrusted candidate subprocesses lack verifier authority.
- `harbor/trial/trial.py` lines 1001–1004 choose step-level verifier user or task-level fallback; lines 1049–1098 start a separate verifier environment, clear its verifier directory, restore collected artifacts, then instantiate verification. The task TOML does not explicitly select a different verifier user, so runtime permission separation must not be inferred from separate mode.
- `harbor/trial/artifact_handler.py` lines 178–249 restore artifacts to original source paths, using sanitized staging and clearing destination directories. Its conventional artifact entry remains broader than the declared package transfer. `harbor/models/trial/paths.py` defines `/solution`, `/tests` and `/logs/verifier/reward.txt`.

The host entry point intentionally depends on host Python/Docker and is not a drop-in secure in-container Harbor verifier. No Docker socket is furnished to make it one. A future Harbor integration must call an independently secured host service or equivalent authority boundary, prove actual artifact filtering/permissions, and validate its lifecycle before claiming Harbor grading support.

Final supported grading uses explicit --timeout30 as shown above; the Python CLI default remains8seconds and is unsuitable for the observed concurrent Docker overhead. Per-run deadlines/revisions are disclosed in PHASE3_VALIDATION.md. The secure Harbor lifecycle itself remains unvalidated.
