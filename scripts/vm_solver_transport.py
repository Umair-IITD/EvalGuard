"""Strict SSH adapter. Construction is offline; methods explicitly contact configured VM."""
import base64
import hashlib
import io
import json
import re
import shlex
import tempfile
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from container_case import archive, command, package_files, unpack, relative


def service_archive(files):
    """Protected service accepts exact regular-file entries, not Docker directory entries."""
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w') as tar:
        for name,data in sorted(files.items()):
            relative(name)
            entry=tarfile.TarInfo(name);entry.size=len(data);entry.mode=0o644
            tar.addfile(entry,io.BytesIO(data))
    return stream.getvalue()


@dataclass(frozen=True)
class VMConfig:
    host: str
    user: str
    identity_file: str
    known_hosts: str
    guest_root: str
    model: str
    python: str
    expected_launcher_sha256: str = ''
    backend: str = 'disabled'
    expected_service_identity_sha256: str = ''
    codex_version: str = '0.177.4'
    launcher: str = '/usr/local/libexec/evalguard-solver-launcher'
    effort: str = 'medium'
    port: int = 22
    codex: str = '/usr/local/bin/codex'

    def public_dict(self):
        from dataclasses import asdict
        return asdict(self)

    def fingerprint(self):
        public=self.public_dict()
        public['known_hosts_sha256']=hashlib.sha256(Path(self.known_hosts).read_bytes()).hexdigest()
        pub=Path(self.identity_file+'.pub')
        public['identity_public_sha256']=hashlib.sha256(pub.read_bytes()).hexdigest() if pub.is_file() else None
        public['guest_runtime_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(__file__).with_name('guest_runtime').glob('*')) if p.is_file()}
        public['source_sha256']={name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                 for name in ('vm_guest.py','vm_solver_transport.py','vm_preflight.py',
                                              'run_calibration.py','calibration_state.py','calibration_grade.py',
                                              'calibration_process.py', 'evidence_paths.py',
                                              'export_solver_bundle.py')}
        return hashlib.sha256(json.dumps(public,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    @classmethod
    def from_dict(cls, data):
        if 'python' not in data:
            raise ValueError('explicit absolute guest Python required')
        cfg = cls(**data)
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.:-]{0,252}', cfg.host):
            raise ValueError('invalid host')
        if not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', cfg.user) or cfg.user == 'root':
            raise ValueError('nonroot guest user required')
        if type(cfg.port) is not int or not 1 <= cfg.port <= 65535:
            raise ValueError('invalid port')
        for path in (cfg.identity_file, cfg.known_hosts):
            if not Path(path).is_absolute() or not Path(path).is_file():
                raise ValueError('explicit existing absolute SSH file required')
        for path in (cfg.guest_root, cfg.python, cfg.codex, cfg.launcher):
            p = PurePosixPath(path)
            if not p.is_absolute() or '..' in p.parts or str(p) != path or any(ord(c)<32 for c in path):
                raise ValueError('normalized absolute guest paths required')
        if not cfg.guest_root.startswith('/home/' + cfg.user + '/'):
            raise ValueError('guest root must be scoped beneath guest home')
        if not cfg.model or not re.fullmatch(r'[A-Za-z0-9_.-]+', cfg.model):
            raise ValueError('explicit model required')
        if cfg.expected_launcher_sha256 and not re.fullmatch(r'[a-f0-9]{64}',cfg.expected_launcher_sha256):
            raise ValueError('invalid launcher pin')
        if cfg.effort not in ('low', 'medium', 'high', 'xhigh'):
            raise ValueError('invalid effort')
        if cfg.backend not in ('disabled','systemd-v1'):
            raise ValueError('unsupported supervisor backend')
        if cfg.backend=='systemd-v1':
            if not re.fullmatch(r'[a-f0-9]{64}',cfg.expected_service_identity_sha256) or not re.fullmatch(r'[a-f0-9]{64}',cfg.expected_launcher_sha256):
                raise ValueError('explicit protected service and client identities required')
            if cfg.python!='/opt/evalguard/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12' or cfg.codex!='/usr/local/bin/codex' or cfg.launcher!='/usr/local/libexec/evalguard-solver-launcher':
                raise ValueError('protected backend requires reviewed fixed runtime paths')
        return cfg


class Transport:
    def __init__(self, config):
        self.config = config

    def _request(self, action, timeout=55, **payload):
        cfg = self.config
        source = Path(__file__).with_name('vm_guest.py').read_text(encoding='utf-8-sig')
        # The trusted helper executes before JSON stdin; remote shell sees only fixed quoted code.
        remote = shlex.join([cfg.python, '-I', '-S', '-c', source])
        argv = ['ssh', '-F', 'none', '-T', '-p', str(cfg.port), '-o', 'BatchMode=yes',
                '-o', 'StrictHostKeyChecking=yes', '-o', 'IdentitiesOnly=yes',
                '-o', 'GlobalKnownHostsFile=none', '-o', 'UpdateHostKeys=no',
                '-o', 'PermitLocalCommand=no', '-o', 'ForwardAgent=no', '-o', 'ClearAllForwardings=yes',
                '-o', 'ConnectTimeout=10', '-o', 'ConnectionAttempts=1',
                '-o', 'UserKnownHostsFile=' + cfg.known_hosts,
                '-i', cfg.identity_file, cfg.user + '@' + cfg.host, remote]
        request = dict(action=action, root=cfg.guest_root, python=cfg.python, codex=cfg.codex,backend=cfg.backend,
                       expected_service_identity_sha256=cfg.expected_service_identity_sha256,
                       model=cfg.model, effort=cfg.effort, launcher=cfg.launcher,
                       codex_version=cfg.codex_version, expected_launcher_sha256=cfg.expected_launcher_sha256, **payload)
        result_base=dict(status='invalid', synthetic=False, termination_verified=False,
                         provider_ok=False, stage='ssh_transport', command_exit_code=None,
                         transport_deadline_seconds=timeout)
        try:
            code, out, _ = command(argv, timeout=timeout, stdin=json.dumps(request).encode())
            if code:
                return dict(result_base, reason_code='ssh_connectivity_failure' if code==255 else 'remote_process_failure',
                            error_type='ProcessExit', command_exit_code=code,
                            safe_message='SSH or remote command failed; termination is unverified.')
            try:
                result = json.loads(out)
            except (ValueError, UnicodeError):
                return dict(result_base,reason_code='helper_protocol_invalid',error_type='ProtocolError',
                            safe_message='Guest response is not valid JSON.')
            if not isinstance(result,dict) or result.get('synthetic') is not False:
                return dict(result_base,reason_code='helper_protocol_invalid',error_type='ProtocolError',
                            safe_message='Guest response is invalid or synthetic.')
            result['transport_deadline_seconds']=timeout
            return result
        except Exception:
            return dict(result_base, reason_code='transport_deadline_or_capture_failure',error_type='TransportError',
                        safe_message='SSH transport failed or exceeded bounds; remote termination is unverified.')

    def check_connection(self):
        return self._request('check')

    def create_trial(self, session_id):
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', session_id):
            raise ValueError('invalid fresh session ID')
        return self._request('create', session=session_id)

    @staticmethod
    def _trial(trial):
        session = trial.get('trial_id')
        if not isinstance(session, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', session):
            raise ValueError('invalid trial receipt')
        return session

    def upload_bundle(self, trial, bundle, hashes):
        bundle=Path(bundle)
        if any(p.is_file() and p.stat().st_nlink!=1 for p in bundle.rglob('*')):
            raise ValueError('hardlinks forbidden')
        files = package_files(bundle)
        actual = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        if len(actual) != 18 or actual != hashes:
            raise ValueError('exact frozen 18-file export required')
        # A caller-supplied list of 18 hashes alone is not a public-material allowlist.
        from export_solver_bundle import export
        with tempfile.TemporaryDirectory(prefix='evalguard-public-check-') as temporary:
            approved = export(Path(temporary)/'bundle')['files_sha256']
        if actual != approved:
            raise ValueError('bundle differs from approved frozen public material')
        payload=service_archive(files) if self.config.backend=='systemd-v1' else archive(files)
        return self._request('upload', session=self._trial(trial), hashes=hashes,
                             archive=base64.b64encode(payload).decode())

    def run_solver(self, trial, prompt, deadline=600):
        if type(deadline) is not int or deadline != 600:
            raise ValueError('fixed 600 second budget required')
        if not isinstance(prompt, str) or len(prompt.encode()) > 262144:
            raise ValueError('invalid prompt')
        return self._request('run', timeout=deadline+150, session=self._trial(trial),
                             prompt=prompt, deadline=deadline)

    def retrieve_candidate(self, trial, dest):
        dest = Path(dest)
        if dest.exists():
            raise ValueError('fresh candidate destination required')
        result = self._request('retrieve', session=self._trial(trial))
        if result.get('status') != 'passed':
            if result.get('synthetic') is not False:
                raise ValueError('synthetic or unlabeled remote receipt')
            return result
        files = unpack(base64.b64decode(result.pop('archive'), validate=True), 'evalguard')
        if not files or len(files)>256 or sum(map(len, files.values()))>4*1024*1024:
            raise ValueError('candidate bounds exceeded')
        for name,data in files.items():
            relative(name)
            if len(data)>1024*1024:
                raise ValueError('candidate file exceeds bound')
        dest.mkdir(parents=True)
        for name,data in files.items():
            path=dest/name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        return dict(status='passed', synthetic=False, package_hashes={n:hashlib.sha256(b).hexdigest() for n,b in files.items()},
                    termination_verified=result.get('termination_verified',False))

    def probe(self, trial, probe, previous_trial=None):
        extra={} if previous_trial is None else {'previous_trial':previous_trial}
        return self._request('probe', timeout=200, session=self._trial(trial), probe=probe,**extra)

    def status(self, trial):
        return self._request('status', session=self._trial(trial))

    def cleanup(self, trial):
        return self._request('cleanup', session=self._trial(trial))





