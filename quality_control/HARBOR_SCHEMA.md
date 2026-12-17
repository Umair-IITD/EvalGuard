# Harbor 0.28.0 packaging evidence and limitations

The installed model is `harbor/models/task/config.py`, TaskConfig schema version 1.4. `scripts/inspect_harbor.py` was executed using the installed Harbor environment's Python, not a separately downloaded package. It called TaskConfig.model_validate on the actual task.toml; parsed values and CLI outputs are saved in harbor-inspection.json.

Actual CLI checks `harbor --version`, `harbor task --help`, and `harbor run --help` exited 0. Version: 0.28.0. No run/trial was submitted.

Disposable scaffold attempts outside the task tree:

1. `harbor task init evalguard-schema-probe --tasks-dir <temporary-directory> --no-pytest --no-solution --no-package --verifier-mode separate`: exit 1, prompted for Organization, aborted on noninteractive stdin; no files generated.
2. Same flags with `local-probe/evalguard-schema-probe`: created the scaffold, then exit 1 while Rich printed a checkmark using Windows cp1252 (`UnicodeEncodeError`). The scaffold config was still inspected.
3. Same fully qualified synthetic name, with child-process-only `PYTHONIOENCODING=utf-8` and `PYTHONUTF8=1`: exit 0. No global environment/configuration change. TemporaryDirectory removed the scaffold, including official template tests; none were copied into the real task.

The generated schema supports the task's proposed settings: agent timeout 600 seconds; verifier timeout 120; separate verifier, no-network; environment build timeout 300; Linux; 1 CPU; 512 MiB memory; 1024 MiB storage; zero GPU. These are proposed assessment packaging budgets, not new application behavior. CPU/memory/network flags were also exercised in plain Docker smoke runs; storage/build/agent/verifier timeout enforcement in a Harbor trial remains untested.

The optional [task] package namespace is omitted; metadata.task_id supplies the assessment ID without inventing a publication namespace. Metadata records prototype status and pending license. No MCP server is configured in the task. Full parsed config contains default empty mcp_servers.

## Artifact destination semantics

Declared artifact: source `/workspace/evalguard`, destination `evalguard`. The destination is relative to the host trial's artifact directory. Upload to the separate verifier restores the original source `/workspace/evalguard`; destination does not translate that path. Harbor stages/sanitizes transferred files and empties the target directory before uploading the package. New submodules under evalguard remain eligible, preserving package extensibility.

The installed `harbor/trial/artifact_handler.py` also normalizes in the conventional `/logs/artifacts` entry. Therefore this TOML does NOT prove that only the package crosses the boundary. Separate mode without a verifier-specific environment uses a fresh top-level environment. Both facts are verified from installed source and schema, not from a completed trial.

## Phase 3 gate / plain Docker fallback

Before any solver trial or reward claim, use a trusted runner to accept only the repaired evalguard package, reject unsafe archive paths/links, create a fresh verifier container with trusted fixtures and trusted verification code, and give the candidate no access to reward artifacts or authoring files. Do not transfer agent-provided data, logs or executable verifier material. Keep the authoring repository unmounted. Use offline application/verification containers with resource bounds. This is a proposed fallback design, not implemented reference code or a verified isolation guarantee.

Future harness/provider transport may require an explicit controlled connectivity policy during agent setup/execution; the application itself needs no network. Current task packaging is not yet a runnable complete Harbor trial because tests/ and solution/ remain empty. No fake reward or solver experiment was run.
