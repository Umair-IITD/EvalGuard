# Reproduce EvalGuard

Obtain the authorized private ZIP or repository. Extract the ZIP to a fresh directory. For a clone, use git archive and extract the committed payload separately. Keep the Git working tree intact. [Archive commands](REPRODUCTION.md)

Use Python 3.12+, Docker Linux/amd64, and RAM and disk for four 512 MiB case containers plus Docker overhead. The pinned pull needs registry access. The build and application cases run offline. Provider credentials are unnecessary.

## Windows PowerShell 7.3+

Run from the extracted root. Phase 5B exercised these Docker and CLI operations through an argument-array wrapper on Windows Docker Desktop.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Remove-Item Env:PYTHONPATH,Env:PYTHONHOME -ErrorAction SilentlyContinue
python --version
docker version
$run = Join-Path $env:TEMP ('evalguard-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
python -B scripts/verify_release_v1.py --out "$run/offline.json"
$base = 'python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'
$tag = 'evalguard-review:' + [guid]::NewGuid().ToString('N')
docker pull --platform linux/amd64 $base
docker build --platform linux/amd64 --network none --pull=false -t $tag tasks/eval-comparability-repair/environment
$img = (docker image inspect $tag --format '{{.Id}}').Trim()
python -B scripts/trusted_grade.py --package tasks/eval-comparability-repair/environment/starter/evalguard --evidence "$run/baseline" --image $img --mode staged --timeout 30 --workers 4 --batch-size 8
python -B scripts/verify_reproduction_v1.py --kind baseline --evidence "$run/baseline" --package tasks/eval-comparability-repair/environment/starter/evalguard --image $img --out "$run/baseline-review.json"
python -B scripts/phase3_validation.py --solution tasks/eval-comparability-repair/solution --destination "$run/solved/evalguard" --receipt "$run/solved/apply.json" --image $img
python -B scripts/verify_reproduction_v1.py --kind apply --evidence "$run/solved/apply.json" --package "$run/solved/evalguard" --image $img --out "$run/apply-review.json"
python -B scripts/trusted_grade.py --package "$run/solved/evalguard" --evidence "$run/oracle" --image $img --mode full --timeout 30 --workers 4 --batch-size 8
python -B scripts/verify_reproduction_v1.py --kind oracle --evidence "$run/oracle" --package "$run/solved/evalguard" --image $img --out "$run/oracle-review.json"
```

Read results.json with reward.txt. Authoritative baseline failure earns 0 after the main case fails and clean control passes. Complete oracle success requires 469/469 and reward 1. Invalid and unresolved runs have no benchmark reward. Filtered results use diagnostic_reward.txt. Keep the actual immutable image ID alongside each receipt.

The recorded runtime was Linux containers on Windows Docker Desktop. Native Linux host execution remains unverified. [Corresponding Linux commands](REPRODUCTION.md)
