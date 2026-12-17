"""Bounded read-only VM runtime readiness; never invokes a model or reads auth."""
import argparse
import json
import shlex
import time
from datetime import datetime, timezone
from pathlib import Path
import vm_solver_transport as vm


def check(config, output, runtime_only=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    calls = []
    original = vm.command

    def audited(argv, **kwargs):
        begin = time.monotonic()
        try:
            code, out, err = original(argv, **kwargs)
            calls.append(dict(argv=argv, exit_code=code,
                              stdout=out.decode(errors='replace'), stderr=err.decode(errors='replace'),
                              elapsed_seconds=time.monotonic()-begin,
                              host_deadline_seconds=kwargs.get('timeout')))
            return code, out, err
        except Exception:
            calls.append(dict(argv=argv, exit_code=None, safe_message='Bounded command failed.',
                              elapsed_seconds=time.monotonic()-begin))
            raise

    vm.command = audited
    try:
        result = vm.Transport(config).check_connection()
        receipt = dict(timestamp=datetime.now(timezone.utc).isoformat(), action='read-only runtime readiness',
                       config=config.public_dict(), connection=result, commands=calls,
                       provider_request_executed=False, credentials_read=False,
                       solver_isolation_verified=False, final_freeze_created=False)
        if result.get('status') == 'passed' and not runtime_only:
            script = '''import json,os,stat,hashlib,sys
from pathlib import Path
p=Path(sys.argv[1]);rows=[]
for x in (p,*p.parents):
 try:
  s=x.lstat();rows.append(dict(path=str(x),exists=True,uid=s.st_uid,mode=oct(stat.S_IMODE(s.st_mode)),symlink=x.is_symlink(),writable=os.access(x,os.W_OK)))
 except FileNotFoundError:rows.append(dict(path=str(x),exists=False))
print(json.dumps(dict(launcher=str(p),exists=p.exists(),paths=rows,sha256=hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() and not p.is_symlink() else None)))
'''
            argv = calls[0]['argv'][:-1] + [shlex.join([config.python, '-I', '-S', '-c', script, config.launcher])]
            code, out, _ = audited(argv, timeout=25, limit=65536)
            receipt['launcher_inspection'] = json.loads(out) if code == 0 else {'status': 'unverified'}
        receipt['status'] = 'runtime-passed' if result.get('status') == 'passed' else 'blocked'
        (output/'connection.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
        return receipt
    finally:
        vm.command = original


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--vm-config', required=True, type=Path)
    p.add_argument('--out-dir', required=True, type=Path)
    p.add_argument('--runtime-only', action='store_true', help='Only interpreter and Codex version/help; no launcher inspection')
    args = p.parse_args()
    config = vm.VMConfig.from_dict(json.loads(args.vm_config.read_text(encoding='utf-8-sig')))
    result = check(config, args.out_dir, args.runtime_only)
    print(json.dumps(dict(status=result['status'], receipt=str(args.out_dir/'connection.json'),
                          full_preflight_passed=False)))
    return 0 if result['status'] == 'runtime-passed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
