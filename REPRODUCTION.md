# Reproduction - private reviewer

Run from a fresh extracted release root. Host prerequisites: Python 3.12+ and Docker with Linux amd64 support, sufficient RAM for four 512 MiB candidate containers plus Docker/host, and free disk. The PowerShell examples use `python`; Linux examples use `python3`. Use the corresponding installed Python executable without changing global configuration. No pip/uv install is needed. Bash is optional for tests/test.sh; it is not a secure Harbor verifier. Initial pinned image download needs network; build does not fetch application dependencies and candidate execution is offline.

## PowerShell workflow reproduced in Phase 5B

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

## Native Linux host workflow documented for reviewers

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

## Offline verification and statistics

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

## Byte-preserving Git delivery (Phase 5B)

A ZIP-extracted payload can be verified directly. A cloned working tree contains .git and is deliberately not a strict inventory payload: do not delete .git and do not weaken inventory validation. The release commits exactly `* -text` in .gitattributes; payload and committed/archive bytes are compared, not assumed from Git settings. Use a committed git archive and a fresh external extraction. Local Git commit creation is not remote GitHub delivery; no remote has been configured or pushed here.

The following workflow is used by the local Phase5B automation; its exact command receipts are retained. PowerShell syntax is checked separately.

```powershell
$ErrorActionPreference = 'Stop'
# From the cloned local/private delivery repository; retain its .git directory.
$archive = Join-Path $env:TEMP ('evalguard-git-' + [guid]::NewGuid().ToString('N') + '.zip')
git archive --format=zip --output=$archive HEAD
if ($LASTEXITCODE) { throw 'Git archive failed' }
$extract = Join-Path $env:TEMP ('evalguard-git-extract-' + [guid]::NewGuid().ToString('N'))
Expand-Archive -LiteralPath $archive -DestinationPath $extract
Set-Location -LiteralPath $extract
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
$check = Join-Path $env:TEMP ('evalguard-git-check-' + [guid]::NewGuid().ToString('N') + '.json')
python -B scripts/verify_release_v1.py --out $check
if ($LASTEXITCODE) { throw 'Offline extracted-release verification failed' }
```

Corresponding Linux host instructions are documented, not executed on a native Linux host:

```sh
set -eu
archive_parent=$(mktemp -d "${TMPDIR:-/tmp}/evalguard-git.XXXXXX")
git archive --format=zip --output="$archive_parent/release.zip" HEAD
mkdir "$archive_parent/extracted"
unzip -q "$archive_parent/release.zip" -d "$archive_parent/extracted"
cd "$archive_parent/extracted"
unset PYTHONPATH PYTHONHOME
python3 -B scripts/verify_release_v1.py --out "$archive_parent/offline.json"
```

Run Docker reproduction only after this extraction check, from the extracted directory. Preserve new evidence outside it. The separate scripts/verify_reproduction_v1.py reviews external receipts against the actual rebuilt image, original source hashes, exact inventory, controls and reward; it does not loosen the historical trusted_path helper.

## Actual Phase 5B results

The local PowerShell git archive / Expand-Archive / offline validation workflow passed. Actual Docker pull/build/inspect and unchanged Python CLI targets ran from a separate Git archive extraction on Windows Docker Desktop, using explicit argument arrays and no authoring PYTHONPATH/PYTHONHOME. The command blocks above are reviewer equivalents; exact arguments, output, exit codes and durations are in quality_control/phase5b_reproduction. The initial reproduction commit is 5450f3a1f659a1c6dd52a48e2f684c381eda899f.

The actual new Linux/amd64 image is sha256:d4570547427a6b908015893e80db53dced641c90dab3857fee34aa452bcc5950 (`/workspace`, user `1000:1000`). Staged baseline reproduced 3/8 executed passes and authoritative reward 0; the actual shell reference application removed a stale module and matched all nine reference hashes; full oracle passed 469/469 and reward 1 in 531.135 seconds; shortcut passed two public cases and failed eight unseen variants (diagnostic reward 0, no benchmark reward). All execution controls and owned cleanups passed. The one pre-existing stopped container was unchanged. The old freeze and model receipts still refer to the historical image; do not substitute the new image or count these runs as model attempts.

The offline verifier's `fresh_docker_reproduction: false` describes that offline invocation only. Actual fresh Docker evidence is in REPRODUCTION_VERIFICATION.json. Linux shell commands are corresponding documentation, not a second native Linux host run. Secure Harbor grading remains unverified.

Phase 5B+ reused these archived Docker results and verified their identities offline. See [cleanup evidence](docs/CLEANUP_EVIDENCE.md) for the archived removal-record gaps. The [quickstart](QUICKSTART.md) gives the short Windows workflow from a fresh extraction.
