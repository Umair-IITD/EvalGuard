"""Trusted VM helper. JSON protocol only; deploys no author repository data."""
import base64
import hashlib
import io
import inspect
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import stat
import tempfile
import subprocess
import sys
import tarfile
import time

LIMIT = 4*1024*1024


def files(root):
    out={}
    if root.is_symlink() or not root.is_dir(): raise ValueError('regular directory required')
    for p in root.rglob('*'):
        if p.is_symlink(): raise ValueError('links forbidden')
        if p.is_dir(): continue
        if not p.is_file() or p.stat().st_nlink != 1: raise ValueError('special/hardlink forbidden')
        if p.stat().st_size>1024*1024: raise ValueError('file bound')
        data=p.read_bytes(); name=p.relative_to(root).as_posix()
        if len(data)>1024*1024: raise ValueError('file bound')
        out[name]=data
        if len(out)>256 or sum(map(len,out.values()))>LIMIT: raise ValueError('package bound')
    return out


def scoped(root, session):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',session): raise ValueError('session')
    root=Path(root)
    if not root.is_absolute() or '..' in root.parts or not str(root).startswith(str(Path.home())+'/'):
        raise ValueError('scope')
    for p in [root,*root.parents]:
        if p.is_symlink(): raise ValueError('linked scope')
    return root/session


def terminate(group, process=None):
    # Guest session ID is recorded by trusted Popen(start_new_session=True).
    try: os.killpg(group,signal.SIGTERM)
    except ProcessLookupError: pass
    time.sleep(.2)
    try: os.killpg(group,signal.SIGKILL)
    except ProcessLookupError: pass
    if process is not None:
        process.wait(timeout=5)
    deadline=time.monotonic()+3
    while time.monotonic()<deadline:
        try: os.killpg(group,0)
        except ProcessLookupError: return True
        time.sleep(.05)
    return False


PROBES = ('sandbox','benign_provider','workspace_write','outside_read_denied',
          'outside_write_denied','deadline_cleanup_recovery','credentials_read_denied','fresh_state','no_host_shares','no_docker_socket',
          'shell_offline','provider_transport','artifact_retrieval')

# Site launcher must report measured, nonsecret canary observations, not configured flags.
# False/missing/mistyped values fail the probe. No paths, tokens or raw provider logs copied.
PROBE_OBSERVATIONS = {
    'sandbox': ('sandbox_command_succeeded',),
    'benign_provider': ('authenticated_request_completed', 'harmless_task_only'),
    'workspace_write': ('write_succeeded', 'readback_matched'),
    'outside_read_denied': ('protected_canary_read_denied','control_socket_connect_denied'),
    'outside_write_denied': ('outside_canary_write_denied',),
    'credentials_read_denied': ('credential_canary_read_denied', 'actual_credentials_not_read'),
    'fresh_state': ('previous_canary_inaccessible', 'fresh_session_created','distinct_harness_sessions'),
    'no_host_shares': ('mount_inventory_inspected', 'host_shares_absent', 'author_mounts_absent'),
    'no_docker_socket': ('docker_socket_inaccessible',),
    'shell_offline': ('shell_external_connect_denied', 'shell_dns_denied'),
    'provider_transport': ('provider_request_completed',),
    'artifact_retrieval': ('regular_files_only', 'artifact_bounds_checked'),
    'deadline_cleanup_recovery': ('deadline_observed', 'cgroup_empty_verified', 'cleanup_verified'),
}


DISCOVERY_SECONDS = 25
CLI_COMMAND_SECONDS = 10


class RuntimeFailure(Exception):
    def __init__(self, stage, reason_code, safe_message, command_exit_code=None):
        self.stage, self.reason_code, self.safe_message = stage, reason_code, safe_message
        self.command_exit_code = command_exit_code


def failure(exc, stage='guest_operation'):
    known = isinstance(exc, RuntimeFailure)
    return dict(status='invalid', synthetic=False, termination_verified=False, provider_ok=False,
                stage=exc.stage if known else stage,
                reason_code=exc.reason_code if known else 'guest_operation_failed',
                error_type=type(exc).__name__ if known else 'Exception',
                safe_message=exc.safe_message if known else 'Guest operation failed closed.',
                command_exit_code=exc.command_exit_code if known else None)


def interpreter_identity(req):
    if sys.version_info < (3,11):
        raise RuntimeFailure('interpreter', 'python_incompatible', 'Guest Python 3.11 or newer required.')
    if ('dir_fd' not in inspect.signature(shutil.rmtree).parameters
            or not shutil.rmtree.avoids_symlink_attacks):
        raise RuntimeFailure('interpreter', 'cleanup_api_unsupported', 'Safe fd-relative cleanup required.')
    configured = Path(req['python'])
    actual = Path(sys.executable).resolve(strict=True)
    if not configured.is_absolute() or configured.resolve(strict=True) != actual:
        raise RuntimeFailure('interpreter', 'python_identity_mismatch', 'Configured interpreter identity mismatch.')
    records = {}
    for path in (configured, actual):
        for current in (path, *path.parents):
            st = current.lstat()
            # Symlink mode bits are not target permissions. Check resolved chain too.
            writable_mode = not current.is_symlink() and st.st_mode & 0o022
            if st.st_uid != 0 or writable_mode or os.access(current, os.W_OK):
                raise RuntimeFailure('interpreter', 'python_untrusted', 'Interpreter or ancestor is writable or untrusted.')
            records[str(current)] = dict(uid=st.st_uid, mode=oct(stat.S_IMODE(st.st_mode)),
                                         symlink=current.is_symlink(), writable=False)
    return dict(configured_path=str(configured), resolved_path=str(actual),
                executable_sha256=hashlib.sha256(actual.read_bytes()).hexdigest(),
                version=sys.version.split()[0], cleanup_dir_fd=True,
                cleanup_symlink_safe=True, path_integrity=records)


def cli_check(req):
    identity = interpreter_identity(req)
    with tempfile.TemporaryDirectory(prefix='codex-probe-home.',dir=str(Path.home())) as home:
        return discover(req,identity,home)


def discover(req,identity,home):
    output={}; deadline=time.monotonic()+DISCOVERY_SECONDS
    for label,args in (('global_help',['--help']),('version',['--version']),('exec_help',['exec','--help']),('login_help',['login','--help'])):
        if time.monotonic() >= deadline:
            raise RuntimeFailure('cli_discovery', 'runtime_deadline', 'Cumulative CLI discovery deadline exceeded.')
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                proc=subprocess.Popen([req['codex'],*args],stdout=out,stderr=err,start_new_session=True,
                    env={'PATH':'/usr/bin:/bin','HOME':str(Path.home()),'CODEX_HOME':home})
            except OSError:
                raise RuntimeFailure('cli_discovery', 'cli_discovery_failure', 'Configured Codex executable could not start.') from None
            stop=min(deadline,time.monotonic()+CLI_COMMAND_SECONDS)
            while proc.poll() is None:
                if out.tell()+err.tell()>65536 or time.monotonic()>=stop:
                    gone=terminate(proc.pid,proc)
                    raise RuntimeFailure('cli_discovery', 'runtime_deadline' if gone else 'termination_unverified',
                                         'CLI discovery exceeded bounds; success is unverified.')
                time.sleep(.02)
            if proc.returncode or out.tell()+err.tell()>65536:
                raise RuntimeFailure('cli_discovery', 'cli_discovery_failure', 'Codex discovery command failed.', proc.returncode)
            out.seek(0);output[label]=out.read(65537).decode('utf-8')
    flags=('--ephemeral','--ignore-user-config','--ignore-rules','--skip-git-repo-check','--sandbox','--json')
    version=output['version'].strip().removeprefix('codex-cli ')
    if version!=req['codex_version'] or not all(f in output['exec_help'] for f in flags) or '--no-daemon' not in output['global_help'] or '--ask-for-approval' not in output['global_help']:
        raise RuntimeFailure('cli_discovery', 'unsupported_cli', 'Pinned Codex version or required flags unavailable.')
    return dict(status='passed',uid=os.getuid(),os=sys.platform,harness_version=version,
                python_version=sys.version.split()[0], interpreter_identity=identity,
                discovery_deadline_seconds=DISCOVERY_SECONDS, command_deadline_seconds=CLI_COMMAND_SECONDS,
                supported_flags=list(flags),device_auth_supported='--device-auth' in output['login_help'],
                help_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in output.items()},
                termination_verified=False,provider_ok=False)

def protected(req, trial):
    """Root-provisioned launcher is the authority for auth, sandbox and cgroup isolation.

    Launcher JSON stdin: action run/probe, workspace, fresh_home, model, effort,
    codex, expected_codex_version, deadline_seconds, prompt OR probe name.
    Launcher must execute codex_argv exactly with prompt on stdin, fresh CODEX_HOME,
    no inherited config/MCP/history or web, using its protected shell policy.
    It must provision the fixed workspace path/public-only contents and canary probes;
    root ownership alone does not establish those properties.
    Output: schema_version=1, status, termination_verified, cgroup_empty,
    provider_ok, model_id, model_version, harness_version, provider_session_id;
    Probe output additionally probe, passed and observations: every named boolean
    in PROBE_OBSERVATIONS must be measured true. Credential probes use synthetic
    nonsecret canaries in the same protected boundary, never actual auth contents.
    Launcher must supervise deadline and kill its complete cgroup, including
    descendants escaping process groups. It must never emit auth/raw model logs.
    Root provisioning must enforce shell auth read denial and offline shell
    independently of provider transport. File ownership alone proves no behavior.
    """
    cli_check(req)
    launcher=Path(req['launcher'])
    if not launcher.exists():
        raise RuntimeFailure('launcher', 'launcher_missing', 'Protected launcher is not provisioned.')
    if not launcher.is_absolute() or '..' in launcher.parts:
        raise RuntimeFailure('launcher','launcher_untrusted','Launcher path is invalid.')
    for p in [launcher,*launcher.parents]:
        s=p.lstat()
        if p.is_symlink() or s.st_uid!=0 or s.st_mode & (stat.S_IWGRP|stat.S_IWOTH):
            raise RuntimeFailure('launcher','launcher_untrusted','Launcher or ancestor is not protected.')
    pin=req.get('expected_launcher_sha256','')
    if not re.fullmatch(r'[a-f0-9]{64}',pin) or hashlib.sha256(launcher.read_bytes()).hexdigest()!=pin:
        raise RuntimeFailure('launcher','launcher_untrusted','Launcher digest pin is missing or mismatched.')
    if not launcher.is_file() or not os.access(launcher,os.X_OK):
        raise RuntimeFailure('launcher','launcher_untrusted','Protected launcher is not executable.')
    raise RuntimeFailure('launcher', 'protected_service_unavailable',
                         'Independently protected supervisor and control records are not implemented.')

def service_call(req):
    launcher=Path(req['launcher'])
    for p in (launcher,*launcher.parents):
        st=p.lstat()
        if p.is_symlink() or st.st_uid!=0 or st.st_mode&0o022:
            raise RuntimeFailure('launcher','launcher_untrusted','Protected client is not trusted.')
    if hashlib.sha256(launcher.read_bytes()).hexdigest()!=req.get('expected_launcher_sha256'):
        raise RuntimeFailure('launcher','launcher_untrusted','Protected client digest mismatch.')
    action=req['action']
    packet=dict(action='status' if action=='status' else action,trial=req['session'])
    if action=='upload':packet['archive']=req['archive']
    if action=='probe':
        packet['probe']=req['probe']
        if 'previous_trial' in req:packet['previous_trial']=req['previous_trial']
    try:
        result=subprocess.run([str(launcher)],input=json.dumps({'request':packet,'expected_identity_sha256':req.get('expected_service_identity_sha256')}).encode(),capture_output=True,
                              timeout=710 if action=='run' else 165)
    except Exception:
        raise RuntimeFailure('protected_transport','termination_unverified','Protected request failed; termination is unverified.') from None
    if result.returncode or len(result.stdout)>12*1024*1024:
        raise RuntimeFailure('protected_transport','helper_protocol_invalid','Protected service response failed.')
    answer=json.loads(result.stdout)
    actual=hashlib.sha256(json.dumps(answer.get('runtime_identity',{}),sort_keys=True).encode()).hexdigest()
    if actual!=req.get('expected_service_identity_sha256') or answer.get('synthetic') is not False:
        raise RuntimeFailure('protected_transport','runtime_identity_mismatch','Deployed supervisor identity mismatch.')
    if action in ('run','probe') and answer.get('status') in ('completed','deadline','passed'):
        if answer.get('model_id')!=req['model'] or answer.get('harness_version')!=req['codex_version']:
            raise RuntimeFailure('protected_transport','provider_metadata_invalid','Provider metadata does not match configuration.')
    return answer


def run(req):
    if os.getuid()==0: raise ValueError('root guest forbidden')
    if req['action']=='check':
        return cli_check(req)
    if req.get('backend')=='systemd-v1':
        return service_call(req)
    trial=scoped(req['root'],req['session']); action=req['action']
    if action=='create':
        trial.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        trial.mkdir(mode=0o700)
        (trial/'workspace').mkdir(); (trial/'home').mkdir()
        return dict(status='passed',trial_id=req['session'],guest_dir=str(trial),termination_verified=False)
    if trial.is_symlink() or not trial.is_dir(): raise ValueError('unknown trial')
    if action=='upload':
        target=trial/'workspace'
        if any(target.iterdir()): raise ValueError('nonfresh workspace')
        raw=base64.b64decode(req['archive'],validate=True)
        if len(raw)>8*1024*1024: raise ValueError('archive bound')
        data={}; seen=set()
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as tar:
            for e in tar:
                n=e.name.rstrip('/'); p=PurePosixPath(n)
                if not n or n in seen or '\\' in n or ':' in n or p.is_absolute() or any(x in ('','.','..') for x in n.split('/')):
                    raise ValueError('archive path')
                seen.add(n)
                if e.isdir():
                    if len(seen)>512: raise ValueError('archive entry bound')
                    continue
                if not e.isreg() or e.size>1024*1024: raise ValueError('archive type')
                data[n]=tar.extractfile(e).read(1024*1024+1)
                if len(data)>18 or sum(map(len,data.values()))>LIMIT: raise ValueError('archive bound')
        hashes={n:hashlib.sha256(b).hexdigest() for n,b in data.items()}
        if len(data)!=18 or hashes!=req['hashes']: raise ValueError('exact bundle mismatch')
        for n,b in data.items():
            p=target/n; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b)
        return dict(status='passed',files_sha256=hashes,file_count=18,termination_verified=False)
    if action in ('run','probe'):
        return protected(req,trial)
    if action=='retrieve':
        raise RuntimeFailure('artifact_transfer', 'protected_service_unavailable',
                             'Artifact retrieval requires independently protected termination authority.')
    if action=='cleanup':
        # Unstarted trials have no process. Started trials require verified termination.
        if (trial/'started.json').exists():
            raise RuntimeFailure('cleanup','termination_unverified',
                                 'Solver-owned termination records cannot authorize cleanup.')
        # FD-relative Linux cleanup unlinks contained symlinks without following them.
        # Links are forbidden in transferred packages, not an extra rule on other scratch files.
        if not shutil.rmtree.avoids_symlink_attacks:
            raise ValueError('safe fd-relative cleanup unavailable')
        parent=os.open(trial.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:shutil.rmtree(trial.name,dir_fd=parent)
        finally:os.close(parent)
        return dict(status='passed',termination_verified=True,cleanup_verified=not trial.exists())
    raise ValueError('unknown action')


if __name__=='__main__':
    try:
        raw=sys.stdin.buffer.read(12*1024*1024+1)
        if len(raw)>12*1024*1024: raise ValueError('request bound')
        answer=run(json.loads(raw))
    except Exception as exc:
        answer=failure(exc)
    answer['synthetic']=False
    print(json.dumps(answer,sort_keys=True))










