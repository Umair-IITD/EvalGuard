"""Build a PRIVATE immutable supervisor deployment bundle; never installs or starts it."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile
from export_solver_bundle import export

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(__file__).with_name('guest_runtime')
FILES=('policy.py','provider_events.py','systemd_control.py','service.py','server.py','worker.py',
       'client.py','install.py','README.md','evalguard-supervisor.service')


def sha(raw):return hashlib.sha256(raw).hexdigest()


def build(metadata,out):
    if out.exists():raise FileExistsError('fresh deployment destination required')
    raw=json.loads(Path(metadata).read_text());rows=[json.loads(line) for line in raw['stdout'].splitlines()]
    binaries={r['path']:r['sha256'] for r in rows if 'path' in r and 'sha256' in r}
    expected={'/usr/local/bin/codex','/usr/bin/bwrap','/usr/bin/systemd-run','/usr/bin/systemctl',
              '/opt/evalguard/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12'}
    if raw['exit_code'] or set(binaries)!=expected:raise ValueError('actual measured binary identities required')
    if not all(r.get('uid')==0 and r.get('writable') is False for r in rows if 'path' in r):
        raise ValueError('untrusted measured binary')
    payload={name:(SOURCE/name).read_bytes() for name in FILES}
    dependencies=dict(binaries)
    for name in FILES:
        if name not in ('install.py','evalguard-supervisor.service'):
            dependencies['/usr/local/libexec/evalguard-supervisor/'+name]=sha(payload[name])
    dependencies['/usr/local/libexec/evalguard-solver-launcher']=sha(payload['client.py'])
    dependencies['/etc/systemd/system/evalguard-supervisor.service']=sha(payload['evalguard-supervisor.service'])
    with tempfile.TemporaryDirectory() as temporary:
        public=export(Path(temporary)/'public')['files_sha256']
    config=dict(model='gpt-6.2-sol',effort='medium',allow_live=False,public_bundle_hashes=public,
                dependencies=dependencies,reviewed_mount_inventory_sha256=None)
    payload['config.json']=(json.dumps(config,sort_keys=True,indent=2)+'\n').encode()
    manifest=dict(purpose='Administrator-reviewed harmless preflight deployment; no live calibration',
                  files_sha256={n:sha(b) for n,b in payload.items()},allow_live=False)
    payload['DEPLOYMENT_MANIFEST.json']=(json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
    identity=dict(dependencies_sha256=dependencies,config_sha256=sha(payload['config.json']))
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as stream:
        for name,data in sorted(payload.items()):
            entry=zipfile.ZipInfo(name,date_time=(2026,12,16,0,0,0));entry.external_attr=0o100600<<16
            entry.compress_type=zipfile.ZIP_DEFLATED;stream.writestr(entry,data)
    return dict(bundle=str(out),bundle_sha256=sha(out.read_bytes()),files_sha256={n:sha(b) for n,b in payload.items()},
                manifest_sha256=sha(payload['DEPLOYMENT_MANIFEST.json']),
                expected_service_identity_sha256=sha(json.dumps(identity,sort_keys=True).encode()),
                expected_launcher_sha256=sha(payload['client.py']),installed=False,
                limitation='Mount-inventory authorization unset; actual supervisor deployment and behavior unverified.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--actual-metadata',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--receipt',required=True,type=Path);a=p.parse_args()
    if a.receipt.exists():raise FileExistsError('fresh bundle receipt required')
    result=build(a.actual_metadata,a.out)
    with a.receipt.open('x') as handle:json.dump(result,handle,indent=2)
    print(json.dumps(result))
