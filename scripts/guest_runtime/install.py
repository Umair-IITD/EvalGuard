"""Administrator-only immutable bundle installation. Never run by the coordinator."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess

CODE=Path('/usr/local/libexec/evalguard-supervisor')
CONFIG=Path('/etc/evalguard-supervisor/config.json')
UNIT=Path('/etc/systemd/system/evalguard-supervisor.service')
CLIENT=Path('/usr/local/libexec/evalguard-solver-launcher')
SOURCES=('policy.py','provider_events.py','systemd_control.py','service.py','server.py','worker.py','client.py','README.md')


def digest(p):
    with p.open('rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()


def protected(p):
    for path in (p,*p.parents):
        s=path.lstat()
        if path.is_symlink() or s.st_uid!=0 or s.st_mode&0o022:raise ValueError('unprotected installation path')


def install(manifest_sha256,start):
    if os.getuid()!=0:raise ValueError('explicit administrator installation required')
    source=Path(__file__).resolve().parent;protected(source)
    manifest=source/'DEPLOYMENT_MANIFEST.json'
    protected(manifest);manifest_bytes=manifest.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest()!=manifest_sha256:raise ValueError('out-of-band manifest identity mismatch')
    data=json.loads(manifest_bytes);payload={}
    names=set(SOURCES)|{'install.py','evalguard-supervisor.service','config.json'}
    if set(data['files_sha256'])!=names:raise ValueError('unexpected bundle inventory')
    for name,expected in data['files_sha256'].items():
        p=source/name;protected(p);s=p.lstat();raw=p.read_bytes()
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>1048576 or hashlib.sha256(raw).hexdigest()!=expected:
            raise ValueError('bundle source mismatch')
        payload[name]=raw
    config=json.loads(payload['config.json'])
    if config['allow_live'] is not False or config['model']!='gpt-6.2-sol' or config['effort']!='medium':
        raise ValueError('initial deployment must be harmless-preflight only')
    for path,expected in config['dependencies'].items():
        if path.startswith(str(CODE)+'/') or path in (str(UNIT),str(CLIENT)):continue
        protected(Path(path))
        if digest(Path(path))!=expected:raise ValueError('actual runtime binary drift')
    for target in (CODE,CONFIG,UNIT,CLIENT,Path('/var/lib/evalguard-supervisor'),Path('/srv/evalguard-trials')):
        if target.exists() or target.is_symlink():raise FileExistsError('refusing to replace an existing deployment')
    workspace=Path('/workspace')
    if workspace.exists():
        protected(workspace)
        if not workspace.is_dir() or any(workspace.iterdir()):raise ValueError('/workspace must be empty')
    else:workspace.mkdir(mode=0o755)
    if not CODE.parent.exists():CODE.parent.mkdir(mode=0o755);CODE.parent.chmod(0o755)
    protected(CODE.parent)
    if not CODE.parent.stat().st_mode&0o001:raise ValueError('libexec traversal unavailable to solver')
    for directory,mode in ((CODE,0o755),(CONFIG.parent,0o700),(Path('/var/lib/evalguard-supervisor'),0o700),(Path('/srv/evalguard-trials'),0o755)):
        directory.mkdir(mode=mode,parents=True);directory.chmod(mode);protected(directory)
    for name in SOURCES:
        target=CODE/name;target.write_bytes(payload[name]);target.chmod(0o644)
    CLIENT.write_bytes(payload['client.py']);CLIENT.chmod(0o755)
    UNIT.write_bytes(payload['evalguard-supervisor.service']);UNIT.chmod(0o644)
    CONFIG.write_bytes(payload['config.json']);CONFIG.chmod(0o600)
    for path,expected in config['dependencies'].items():
        protected(Path(path))
        if digest(Path(path))!=expected:raise ValueError('installed identity mismatch')
    subprocess.run(['/usr/bin/systemctl','daemon-reload'],check=True,timeout=20)
    if start:subprocess.run(['/usr/bin/systemctl','start','evalguard-supervisor.service'],check=True,timeout=30)
    print(json.dumps(dict(installed=True,started=start,enabled_at_boot=False,allow_live=False,
                          manifest_sha256=manifest_sha256,config_sha256=digest(CONFIG))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest-sha256',required=True)
    p.add_argument('--start-preflight',action='store_true')
    a=p.parse_args();install(a.manifest_sha256,a.start_preflight)
