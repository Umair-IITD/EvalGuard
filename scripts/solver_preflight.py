"""Docker feasibility or explicitly configured harmless VM runtime preflight; no solves."""
import argparse
import json
import subprocess
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--image')
    target.add_argument('--vm-config', type=Path)
    parser.add_argument('--public-bundle', type=Path)
    parser.add_argument('--public-hashes', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('fresh output file required')
    if args.vm_config:
        from vm_solver_transport import VMConfig
        from vm_preflight import preflight
        if not args.public_bundle or not args.public_hashes:
            parser.error('VM preflight requires explicit public bundle and trusted hashes')
        config = VMConfig.from_dict(json.loads(args.vm_config.read_text(encoding='utf-8-sig')))
        raw = json.loads(args.public_hashes.read_text(encoding='utf-8-sig'))
        expected = raw.get('files_sha256', raw)
        receipt = preflight(config, public_bundle=args.public_bundle, public_hashes=expected)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open('x', encoding='utf-8') as handle:
            json.dump(receipt, handle, sort_keys=True, indent=2)
        print(json.dumps({'status': receipt['status'], 'receipt': str(args.out)}))
        return 0 if receipt['status'] == 'passed' else 2
    if not args.image.startswith('sha256:'):
        parser.error('immutable image ID required')
    checks = []
    for command in [['--version'], ['help', 'sandbox'], ['sandbox', '--', '/bin/sh', '-c', 'printf harmless-canary']]:
        invocation = ['docker', 'run', '--rm', '--network', 'none', '--memory', '512m',
                      '--memory-swap', '512m', '--cpus', '0.5', '--pids-limit', '64',
                      '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                      args.image, *command]
        started = time.monotonic()
        result = subprocess.run(invocation, capture_output=True, text=True, timeout=60)
        checks.append(dict(command=invocation, elapsed_seconds=time.monotonic()-started,
                           exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dict(image_id=args.image, checks=checks,
        solver_transport_verified=False, solver_isolation_verified=False,
        limitations=['Version/help and harmless print sandbox canary only; no auth or provider requests',
                     'Sandbox cannot start under tested default namespace restrictions; auth-read and shell-network boundaries unverified']), indent=2))
    print(json.dumps({'receipt': str(args.out), 'exit_codes': [x['exit_code'] for x in checks]}))


if __name__ == '__main__':
    raise SystemExit(main())


