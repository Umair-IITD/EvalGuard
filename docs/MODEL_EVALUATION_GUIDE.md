# Model evaluation

## Bring your own coding agent

Export using python -B scripts/export_solver_bundle.py --destination <fresh-external-public-dir>. Save stdout as the trusted hash receipt outside the solver workspace. Start a fresh isolated session with just those files and the approved instruction. Use comparable budgets, historically 600 seconds, and verify that the external harness enforces isolation, resets and termination. Keep tests, reference, expectations and previous candidates or feedback on the reviewer side.

After termination, collect only the repaired evalguard package within the existing path, type, count and byte bounds. Grade against the actual immutable image built from the original Dockerfile.

```text
python -B scripts/trusted_grade.py --package <repaired-evalguard-dir> --evidence <fresh-output-dir> --image <actual-immutable-id> --mode full --timeout 30 --workers 4 --batch-size 8
```

Record model and revision if known, harness, budget, run and session IDs, input and package hashes, receipts and verdicts. The grader is model-independent. A different agent still needs verified external isolation and comparable execution conditions. [Protocol and result interpretation](EVALUATION_PROTOCOL.md)

## Protected Codex calibration

Use an independently reviewed protected VM deployment. Collect a current actual preflight, reviewed mount evidence, verified configuration and explicit live authorization. Obtain clean repeated QC and apply receipts for the new trusted experiment. Build a new runtime manifest and use calibration_protocol.py freeze with --image-id, repeated --baseline, --oracle and --apply inputs, --public-bundle, --preflight and --out. The file references used by the freeze must resolve within that experiment's trusted root. The public bundle stays external. [Deployment requirements](VM_SETUP_GUIDE.md)

```text
python -B scripts/run_calibration.py --live-approved --freeze <new-freeze> --public-bundle <public-dir> --vm-config <private-config> --vm-preflight <new-vm-receipt> --runtime-checks <new-runtime-manifest> --remaining-seconds <authorized-budget> --output <new-trial-dir> --manifest <new-manifest>
python -B scripts/calibration_protocol.py aggregate --freeze <new-freeze> --manifest <new-manifest> --out <fresh-summary>
```

The coordinator requires at least 1920 seconds of authorized remaining overall time. It enforces a separate 600-second solver budget and runs one solver followed by one grader. Its dry-run mode exercises synthetic bookkeeping only. Keep fresh trials in a separate manifest. The original runtime and calibration are closed evidence tied to the historical identity. [Original model summary](../evaluation/model_summary.json)
