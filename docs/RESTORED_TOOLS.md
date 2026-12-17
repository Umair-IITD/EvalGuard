# Restored tooling and documentation inventory

Each source path is relative to the master repository. The same relative path is used in this release. Their SHA-256 hashes appear in the [payload inventory](../SUBMISSION_INVENTORY.json), which records their master provenance.

| Restored path | Purpose and dependencies | Actual Phase 5B+ scope |
| --- | --- | --- |
| `scripts/build_supervisor_bundle.py` | Package guest supervisor sources and the public hash manifest. Uses stdlib, `guest_runtime`, `export_solver_bundle` and trusted measured binary metadata. | CLI help and synthetic archive build passed. Output started with live disabled and no approved mount digest. Real administrator deployment requires compatible guest measurements and authorization. |
| `scripts/check_actual_vm_readiness.py` | Run strict SSH prerequisite probes against the configured Python, Codex, Bubblewrap and systemd. Uses `vm_solver_transport`, `guest_runtime` and OpenSSH. | CLI help passed. Actual probes require a compatible guest, verified host key, isolated solver account and machine-specific config. Live readiness receipts require separate exposure review before redistribution. |
| `scripts/solver_preflight.py` | Run harmless solver probes and produce a runtime-evidence receipt. Uses transport, guest runtime, configured public export and experiment-state helpers. Its legacy Docker mode requires Docker. | CLI help passed. VM/provider and Docker paths were not executed in this phase. Synthetic receipts confer no live authorization. |
| `scripts/check_guest_supervisor.py` | Test supervisor request, policy, process and archive handling. Uses Python stdlib, protected guest runtime sources and fixture setup. | 36 tests, 16 POSIX-dependent skips on Windows, no failures. |
| `scripts/check_vm_transport.py` | Test strict SSH request/reply validation, guest helper and artifact boundaries. Uses transport modules, fixture setup and stdlib. | 20 tests, one symlink privilege skip, no failures. |
| `scripts/check_calibration_harness.py` | Test experiment state, receipt gates, trial lifecycle and synthetic coordinator regressions. Uses coordinator, freeze/state/grading helpers and trusted fixture metadata. | 55 tests passed, including local owned-child cleanup and synthetic trial paths. No authenticated model call. |
| `scripts/check_infrastructure_corrections.py` | Test targeted runtime, packaging and evidence-path corrections using the trusted helpers and guest runtime sources. | 33 tests passed. Platform-dependent guest controls still require Linux runtime evidence. |
| `scripts/check_remediation_local.py` | Exercise deterministic local fixture, Unicode and accounting regressions. Uses trusted `test_behavior` metadata, reference/starter, and execution helpers. | Exit 0 from the release with a local process adapter. No Docker evidence produced. |

Restore preserves the eight source files byte-for-byte. The release-only inventory import scan recognizes the trusted test-module dependency of the remediation test. Standard grading and strict inventory verification are unchanged. Use Python 3.12 for the documented workflow. Operational guest dependencies and their measurement process are in the [VM setup guide](VM_SETUP_GUIDE.md).

| Document group | Review purpose |
| --- | --- |
| [README](../README.md), [quickstart](../QUICKSTART.md), [reproduction](../REPRODUCTION.md) | Entry points, committed-payload verification and actual build/grading workflow |
| [Architecture](ARCHITECTURE.md), [design](DESIGN_DECISIONS.md), [security](SECURITY_MODEL.md) | System boundaries, frozen policies and observed isolation |
| [Evaluation protocol](EVALUATION_PROTOCOL.md), [VM setup](VM_SETUP_GUIDE.md), [model evaluation](MODEL_EVALUATION_GUIDE.md) | Reusable Docker and protected Codex workflows, requirements and authorization boundaries |
| [Results](BENCHMARK_RESULTS.md), [evidence guide](EVIDENCE_GUIDE.md), [cleanup](CLEANUP_EVIDENCE.md), [compliance](ASSESSMENT_COMPLIANCE.md) | Actual outcomes, audit pointers, known gaps and original assessment mapping |
| [Contributing](../CONTRIBUTING.md), [consolidation](CONSOLIDATION_PLAN.md), [provenance](../PROVENANCE.md), [limitations](../LIMITATIONS.md), [time](../PORTFOLIO_TIME_LOG.md) | Versioning rules, delivery plan, sources and exposure, interpretation and accounting |
