# Protected VM setup

This guide is for a separately authorized future deployment. Historically the protected route used Ubuntu 22.04.5 LTS x86_64, systemd 249 with cgroup containment, Bubblewrap, OpenSSH, protected CPython 3.12.16 and Codex CLI 0.177.4. The implementation pins paths and account assumptions. Recheck the actual guest. [Security model](SECURITY_MODEL.md)

1. Provision a dedicated non-admin solver account. The shipped service and policy assume evalsolver, UID 1001 and the associated fixed layout. The guest requires systemd transient units, observable populated and empty cgroups, native sandbox permissions, and root-owned protected files. A different account layout requires source review and a new verified runtime.
2. Verify the guest host key independently. Store it in a dedicated host-side known-hosts file and use an explicit local SSH identity. Keep actual connection JSON and authentication files outside the package.
3. Use the supported Codex device sign-in locally on the guest and check the pinned CLI's actual options. Protect credentials and prior state from the shell. Preserve the authenticated home and use isolated trial state.
4. Run the read-only runtime check with a trusted configuration. Even --runtime-only makes a real SSH connection. It checks runtime capability, while isolation requires the later behavioral preflight.

```text
python -B scripts/check_actual_vm_readiness.py --vm-config <private-config> --out-dir <fresh-private-output> --runtime-only
python -B scripts/build_supervisor_bundle.py --actual-metadata <measured-binaries-json> --out <fresh-bundle.zip> --receipt <fresh-receipt.json>
```

The builder input is different from the readiness receipt. It requires exit_code 0 and a stdout string containing measured JSON lines for the five binary paths in the builder. Records contain path, sha256, uid equal to 0 and writable equal to false. The operator must independently measure protected dependencies, including actual account writability and the path chain. There is no portable provisioning or binary-measurement entry point for the full deployment.

The output is an initial allow_live=false bundle with mount authorization unset. An administrator reviews the bundle, verifies the manifest hash independently and extracts it into protected root-owned storage. The supplied installer accepts --manifest-sha256 and optional --start-preflight. It refuses pre-existing deployment targets and leaves boot enablement off. Use the pinned protected interpreter. [Installer](../scripts/guest_runtime/install.py)

```text
python -B scripts/solver_preflight.py --vm-config <private-config> --public-bundle <public-dir> --public-hashes <export-receipt> --out <fresh-private-preflight.json>
```

This VM operation includes a harmless authenticated request. A separate Docker feasibility mode cannot prove VM isolation. Collect the actual normalized mount inventory where authorization is unarmed, then obtain independent review. The historical mount and live-authorization transitions were administrator-managed. No portable updater or automatic live enablement is supplied. Require explicit approval for any live configuration, reverify the deployed identity and repeat harmless preflight before a new freeze.

Verify trial cleanup and absence of active cgroups before stopping the reviewed supervisor service and shutting down the dedicated guest through normal administrator controls. Preserve sanitized receipts. [Experiment setup](MODEL_EVALUATION_GUIDE.md)

| Configuration field | Local value |
|---|---|
| host, port, user | Guest endpoint and dedicated nonroot account. |
| identity_file, known_hosts | Absolute existing files on the trusted host. Keep paths in private local configuration. |
| guest_root | Normalized path beneath the configured user's guest home. Protected service controls its actual trial storage separately. |
| backend | systemd-v1 for protected service. The default disabled fails closed. |
| python, codex, launcher | Fixed absolute protected paths specified in VMConfig validation. |
| expected_launcher_sha256, expected_service_identity_sha256 | Independently verified current 64-hex identities. |
| codex_version, model, effort | Compatible CLI and selected alias and effort. Historical settings were 0.177.4, gpt-6.2-sol and medium. |

This field reference contains no usable connection configuration. Phase 5B+ checked local tooling only. [VMConfig source](../scripts/vm_solver_transport.py)
