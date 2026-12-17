"""Apply actual solve.sh to fresh original image, extract only validated repaired package."""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from container_case import archive, command, package_files, unpack


def prepare_reference(solution, destination, image='evalguard-phase2:local'):
    solution, destination = Path(solution), Path(destination)
    if destination.exists():
        raise ValueError('destination must be new for independent extraction')
    code,raw,err=command(['docker','image','inspect',image,'--format','{{.Id}}'])
    if code: raise RuntimeError('reference base image unavailable: '+err.decode(errors='replace'))
    image_id=raw.decode().strip()
    transfer = {}
    payload=[solution/'solve.sh', *(solution/'reference/evalguard').rglob('*')]
    for file in payload:
        if '__pycache__' in file.parts or file.suffix=='.pyc': continue
        if file.is_symlink() or (not file.is_dir() and not file.is_file()):
            raise ValueError('unsafe solution payload')
        if file.is_file():
            transfer['solution/' + file.relative_to(solution).as_posix()] = file.read_bytes()
    script = 'touch /workspace/evalguard/stale_phase3_probe.py; chmod +x /workspace/solution/solve.sh; test -x /workspace/solution/solve.sh; /workspace/solution/solve.sh; test ! -e /workspace/evalguard/stale_phase3_probe.py'
    code, out, err = command(['docker', 'create', '--network', 'none', '--user', '1000:1000',
                              '--cpus', '1', '--memory', '512m', '--cap-drop', 'ALL',
                              '--security-opt', 'no-new-privileges', image_id, 'sh', '-eu', '-c', script])
    if code:
        raise RuntimeError(err.decode(errors='replace'))
    cid = out.decode().strip()
    try:
        code, _, err = command(['docker', 'cp', '-', cid + ':/workspace'], stdin=archive(transfer))
        if code:
            raise RuntimeError(err.decode(errors='replace'))
        started_utc=datetime.now(timezone.utc).isoformat()
        started=time.monotonic()
        code, out, err = command(['docker', 'start', '-a', cid], timeout=30)
        elapsed=time.monotonic()-started
        finished_utc=datetime.now(timezone.utc).isoformat()
        inspect_code, state, _ = command(['docker', 'inspect', cid, '--format', '{{json .State}}'])
        if code or inspect_code or json.loads(state)['ExitCode']:
            raise RuntimeError('solve.sh failed: ' + err.decode(errors='replace'))
        code, raw, err = command(['docker', 'cp', cid + ':/workspace/evalguard', '-'])
        if code:
            raise RuntimeError(err.decode(errors='replace'))
        files = unpack(raw, 'evalguard', limit=4*1024*1024)
        if destination.exists():
            raise ValueError('destination must be new for independent extraction')
        destination.mkdir(parents=True)
        for name, value in files.items():
            path = destination / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        package_files(destination)
        return {'solve_exit': 0, 'image_id': image_id, 'stale_package_file_removed': True,
                'container_id':cid,'execution_started_utc':started_utc,
                'execution_finished_utc':finished_utc,'execution_elapsed_seconds':elapsed,
                'solution_hashes': {n: hashlib.sha256(b).hexdigest() for n,b in transfer.items()},
                'package_hashes': {n: hashlib.sha256(b).hexdigest() for n,b in files.items()},
                'stdout': out.decode(errors='replace'), 'stderr': err.decode(errors='replace')}
    finally:
        cleanup_code, _, cleanup_error = command(['docker', 'rm', '-f', cid])
        if cleanup_code:
            raise RuntimeError('container cleanup failed: ' + cleanup_error.decode(errors='replace'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--solution', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--image', default='evalguard-phase2:local')
    args = parser.parse_args()
    if args.receipt.exists(): raise FileExistsError('refusing to overwrite prior solve receipt')
    result = prepare_reference(args.solution, args.destination, args.image)
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(result, sort_keys=True, indent=2), encoding='utf-8')
    print(json.dumps({'solve_exit': result['solve_exit'], 'files': len(result['package_hashes'])}))


if __name__ == '__main__':
    main()
