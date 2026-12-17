# Reproduction - private reviewer

Run from a fresh extracted release root. Host prerequisites: Python 3.12+ and Docker with Linux amd64 support, sufficient RAM for four 512 MiB candidate containers plus Docker/host, and free disk. The PowerShell examples use `python`; Linux examples use `python3`. Use the corresponding installed Python executable without changing global configuration. No pip/uv install is needed. Bash is optional for tests/test.sh; it is not a secure Harbor verifier. Initial pinned image download needs network; build does not fetch application dependencies and candidate execution is offline.

## PowerShell - Phase 5B, not executed during Phase 5A

```powershell
$ErrorActionPreference = 'Stop'
$base = 'python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
docker pull --platform linux/amd64 $base
if ($LASTEXITCODE) { throw 'Pinned base pull failed' }
docker build --platform linux/amd64 --network none --pull=false -t evalguard-review:local tasks/eval-comparability-repair/environment
if ($LASTEXITCODE) { throw 'Task image build failed' }
$img = (docker image inspect evalguard-review:local --format '{{.Id}}').Trim()
if ($LASTEXITCODE) { throw 'Image inspect failed' }
Write-Output $img
$run = Join-Path $env:TEMP ('evalguard-reproduction-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
python -B scripts/trusted_grade.py --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence "$run/baseline" --image $img --mode staged --timeout 30 --workers 4 --batch-size 8
if ($LASTEXITCODE) { throw 'Baseline command failed; inspect receipt' }
python -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination "$run/solved/evalguard" --receipt "$run/solved/apply.json" --image $img
if ($LASTEXITCODE) { throw 'Reference application failed' }
python -B scripts/trusted_grade.py --package "$run/solved/evalguard" --evidence "$run/oracle" --image $img --mode full --timeout 30 --workers 4 --batch-size 8
if ($LASTEXITCODE) { throw 'Oracle command failed; inspect receipt' }
python -B scripts/reproduce_probes.py --destination "$run/shortcut" --image $img --probe shortcut
if ($LASTEXITCODE) { throw 'Shortcut diagnostic did not fail as expected' }
python -c "import json,pathlib,sys;r=pathlib.Path(sys.argv[1]);b=json.loads((r/'baseline/results.json').read_text());o=json.loads((r/'oracle/results.json').read_text());assert b['authoritative'] and b['benchmark_reward']==0;assert o['authoritative'] and o['benchmark_reward']==1 and o['executed_case_count']==469 and o['full_suite_completed'];print('baseline0/oracle1 confirmed')" "$run"
if ($LASTEXITCODE) { throw 'Structured reproduction assertions failed' }

```

## Linux shell - Phase 5B, documented but not executed during Phase 5A

`python3 --version` must identify Python 3.12+. The optional tests/test.sh wrapper uses `python`; the commands below do not require that wrapper.

```sh
set -eu
base='python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
docker pull --platform linux/amd64 "$base"
docker build --platform linux/amd64 --network none --pull=false -t evalguard-review:local tasks/eval-comparability-repair/environment
img=$(docker image inspect evalguard-review:local --format '{{.Id}}')
printf '%s\n' "$img"
run=$(mktemp -d "${TMPDIR:-/tmp}/evalguard-reproduction.XXXXXX")
python3 -B scripts/trusted_grade.py --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence "$run/baseline" --image "$img" --mode staged --timeout 30 --workers 4 --batch-size 8
python3 -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination "$run/solved/evalguard" --receipt "$run/solved/apply.json" --image "$img"
python3 -B scripts/trusted_grade.py --package "$run/solved/evalguard" --evidence "$run/oracle" --image "$img" --mode full --timeout 30 --workers 4 --batch-size 8
python3 -B scripts/reproduce_probes.py --destination "$run/shortcut" --image "$img" --probe shortcut
python3 -c "import json,pathlib,sys;r=pathlib.Path(sys.argv[1]);b=json.loads((r/'baseline/results.json').read_text());o=json.loads((r/'oracle/results.json').read_text());assert b['authoritative'] and b['benchmark_reward']==0;assert o['authoritative'] and o['benchmark_reward']==1 and o['executed_case_count']==469 and o['full_suite_completed'];print('baseline0/oracle1 confirmed')" "$run"

```

Baseline should fail the main case and pass the clean control; staged failure is not full coverage. Oracle success requires 469/469 and no infrastructure errors. Inspect actual results/reward files; CLI exit zero alone is insufficient. Keep new receipts and the actual rebuilt immutable image ID. A fresh build may have a different image ID: never substitute it into the original historical freeze or combine fresh reproduction with the original calibration. The historical image was sha256:ce466ec2af4d7e56f4d0b52cc5b3c95e4d1fd8357243e28cbfcb32dbdf74d79a. If a case/startup/copy/resource error occurs, preserve the receipt rather than interpreting it as a model failure.

Complete model grades took 468-658 seconds; original QC oracles took 866-982 seconds. Reserve approximately 1800 seconds for a full reproduction grade on a suitable machine; this is an untested recommendation, not an observed Harbor timeout. Run one four-worker grader at a time. Keep original source immutable and use fresh evidence destinations outside the release as above; reset means a new original container and destination, not deleting historical evidence.

## Offline validation and statistics - Phase 5A checks

```powershell
$out = Join-Path $env:TEMP ('evalguard-offline-' + [guid]::NewGuid().ToString('N') + '.json')
python -B scripts/verify_release_v1.py --out $out
$stats = Join-Path $env:TEMP ('evalguard-stats-' + [guid]::NewGuid().ToString('N') + '.json')
python -B scripts/calibration_protocol.py aggregate --freeze quality_control/phase3_remediation/final-freeze.json --manifest evaluation/trial_manifest.json --out $stats
$public = Join-Path $env:TEMP ('evalguard-public-' + [guid]::NewGuid().ToString('N'))
python -B scripts/export_solver_bundle.py --destination $public
```

```sh
review_parent=$(mktemp -d "${TMPDIR:-/tmp}/evalguard-offline.XXXXXX")
out="$review_parent/verification.json"
python3 -B scripts/verify_release_v1.py --out "$out"
stats="$review_parent/statistics.json"
python3 -B scripts/calibration_protocol.py aggregate --freeze quality_control/phase3_remediation/final-freeze.json --manifest evaluation/trial_manifest.json --out "$stats"
public_parent=$(mktemp -d "${TMPDIR:-/tmp}/evalguard-public.XXXXXX")
python3 -B scripts/export_solver_bundle.py --destination "$public_parent/bundle"
```

The offline verifier recreates the original freeze identically in scratch through the existing producer, validates both consumers, checks exactly 18 public files and fingerprint 47af6a683f438e986bae43e0b2bdd41d65d32328da0955f93d596ffae22ad41f, revalidates original baseline/oracle/apply evidence, checks five candidate packages/rewards and aggregation, loads supported CLI help, scans credentials/paths, and checks inventory/import closure. It does not run candidate modules on host, create a Docker container, connect to the VM or contact a model. Its VM check binds the recorded frozen fingerprint; machine-specific SSH/config recomputation is intentionally unavailable in the release. No new live calibration is authorized by these instructions. Plain Docker is authoritative; secure Harbor-managed grading is unverified.
