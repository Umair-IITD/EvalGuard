"""Trusted host executor. Only a validated package and one fixture enter each container."""
import hashlib
import json
import io
import tarfile
from pathlib import Path
from container_case import archive, command, package_files, relative, unpack
from execution_policy import (DEFAULT_CASE_TIMEOUT_SECONDS, require_timeout, observed_controls,
                              control_errors, abnormal_exit, signal_style_exit, known_missing_path,
                              container_runtime_seconds, timeout_attributable)

LAUNCH = '''import os,shutil,json
from pathlib import Path
for name in ('evalguard','data','output'):
 p=Path('/workspace')/name
 if p.exists(): shutil.rmtree(p)
 if name != 'output': shutil.move('/workspace/payload/'+name,str(p))
 else: p.mkdir()
s=json.loads(os.environ.pop('CASE_SETUP'))
out=Path(s['output_path'])
if s.get('sentinel') is not None or s.get('alias') in ('symlink','hardlink'): out.parent.mkdir(parents=True,exist_ok=True)
if s.get('sentinel') is not None and not s.get('alias'): out.write_bytes(bytes.fromhex(s['sentinel']))
if s.get('alias'):
 target=Path('/workspace/data')/s.get('alias_target','runs.json')
 if s['alias']=='symlink': out.symlink_to(target)
 elif s['alias']=='hardlink': os.link(target,out)
shutil.rmtree('/workspace/payload')
os.execv('/usr/local/bin/python',['python','-B','-m','evalguard','compare']+json.loads(os.environ.pop('CASE_ARGV')))
'''


def hashes(files):
    return {name: hashlib.sha256(value).hexdigest() for name, value in sorted(files.items())}


class DockerExecutor:
    def __init__(self, package, image='evalguard-phase2:local', timeout=DEFAULT_CASE_TIMEOUT_SECONDS):
        self.package = package_files(Path(package))
        self.image, self.timeout = image, require_timeout(timeout)
        self.records = []
        self.package_hashes = hashes(self.package)
        code, raw, err = command(['docker', 'image', 'inspect', image, '--format', '{{.Id}}'])
        if code:
            raise RuntimeError('cached candidate image unavailable: ' + err.decode(errors='replace'))
        self.image_id = raw.decode().strip()

    def run(self, case_id, files, argv, setup=None):
        setup = dict(setup or {})
        files = {relative(key): value for key, value in files.items()}
        before = setup.get('sentinel')
        if setup.get('alias'):
            before = files[setup.get('alias_target', 'runs.json')]
        result = dict(case_id=case_id, exit_code=None, stdout='', stderr='', report_bytes=None,
                      input_before=hashes(files), input_after={}, output_before=before,
                      output_after=None, infrastructure_error=None, execution_error=None)
        cid = None
        try:
            if len(files) > 256 or sum(map(len, files.values())) > 4 * 1024 * 1024:
                raise ValueError('fixture transfer bound exceeded')
            if setup.get('alias_target'):
                relative(setup['alias_target'])
            if setup.get('alias') not in (None, 'direct', 'symlink', 'hardlink'):
                raise ValueError('unknown trusted alias setup')
            transfer = {'payload/evalguard/' + n: b for n, b in self.package.items()}
            transfer.update({'payload/data/' + n: b for n, b in files.items()})
            output_indices = [i for i, arg in enumerate(argv) if arg == '--output']
            if not output_indices or output_indices[-1] + 1 >= len(argv):
                raise ValueError('trusted case missing output path')
            output_path = argv[output_indices[-1] + 1]
            if not output_path.startswith('/workspace/'):
                raise ValueError('trusted output path outside workspace')
            relative(output_path[len('/workspace/'):])
            encoded_setup = dict(setup, output_path=output_path)
            if before is not None and 'sentinel' in encoded_setup:
                encoded_setup['sentinel'] = encoded_setup['sentinel'].hex()
            args = ['docker', 'create', '--network', 'none', '--user', '1000:1000',
                    '--cpus', '1', '--memory', '512m', '--memory-swap', '512m', '--pids-limit', '64',
                    '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                    '--log-driver', 'none', '--workdir', '/workspace',
                    '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONUNBUFFERED=1',
                    '--env', 'CASE_SETUP=' + json.dumps(encoded_setup),
                    '--env', 'CASE_ARGV=' + json.dumps(argv), self.image_id,
                    'python', '-B', '-c', LAUNCH]
            code, raw, err = command(args)
            if code:
                raise RuntimeError('docker create: ' + err.decode(errors='replace'))
            cid = raw.decode().strip()
            code, raw, err = command(['docker', 'inspect', cid, '--format', '{{json .}}'])
            if code:
                raise RuntimeError('pre-start docker inspect failed: '+err.decode(errors='replace'))
            controls=observed_controls(json.loads(raw))
            result['prestart_security_controls']=controls
            violations=control_errors(controls,self.image_id)
            if violations:
                raise RuntimeError('pre-start isolation policy mismatch: '+','.join(violations))
            code, _, err = command(['docker', 'cp', '-', cid + ':/workspace'], stdin=archive(transfer))
            if code:
                raise RuntimeError('docker cp input: ' + err.decode(errors='replace'))
            try:
                _, stdout, stderr = command(['docker', 'start', '-a', cid], timeout=self.timeout, limit=1024*1024)
            except RuntimeError as exc:
                if str(exc) not in ('command timeout', 'capture size exceeded'):
                    raise
                command(['docker', 'kill', cid])
                result['exit_code'] = 124
                result['stderr'] = str(exc)
                result['execution_error'] = str(exc)
            else:
                result['stdout'] = stdout.decode('utf-8', errors='replace')
                result['stderr'] = stderr.decode('utf-8', errors='replace')
            code, state_raw, err = command(['docker', 'inspect', cid, '--format', '{{json .}}'])
            if code:
                raise RuntimeError('docker inspect failed')
            inspection = json.loads(state_raw)
            state = inspection['State']
            result['security_controls']=observed_controls(inspection)
            violations=control_errors(result['security_controls'],self.image_id)
            if violations:
                raise RuntimeError('post-execution isolation policy mismatch: '+','.join(violations))
            result['docker_state']={k:state.get(k) for k in ('ExitCode','OOMKilled','Error','Running','Status','StartedAt','FinishedAt')}
            result['container_runtime_seconds']=container_runtime_seconds(state)
            result['signal_style_exit']=signal_style_exit(state)
            if result['execution_error']=='command timeout' and not timeout_attributable(state,self.timeout):
                result['infrastructure_error']='deadline exceeded without confirmed candidate runtime; investigate Docker startup/transport'
            abnormal=abnormal_exit(state)
            if abnormal and not result['execution_error']:
                result['execution_error']=abnormal

            if state.get('Running') or state.get('Error'):
                raise RuntimeError('container runtime error: ' + str(state.get('Error')))
            if result['exit_code'] is None:
                result['exit_code'] = state['ExitCode']
            data_after = {}
            code, raw, err = command(['docker', 'cp', cid + ':/workspace/data', '-'])
            if code:
                if not known_missing_path(err,'/workspace/data'):
                    raise RuntimeError('input artifact copy failed: '+err.decode(errors='replace'))
                result['input_after'] = {'__artifact_error__': 'missing input directory'}
            else:
                try:
                    data_after = unpack(raw, 'data')
                    result['input_after'] = hashes({name: data_after[name]
                                                    for name in files if name in data_after})
                except ValueError as exc:
                    result['input_after'] = {'__artifact_error__': str(exc)}
            try:
                code, raw, err = command(['docker', 'cp', cid + ':' + output_path, '-'], limit=2*1024*1024)
            except RuntimeError as exc:
                if str(exc)!='capture size exceeded':
                    raise
                result['execution_error']='candidate_artifact_error: report transfer exceeds limit'
                code,raw,err=1,b'',b''
            if code != 0 and result['execution_error']!='candidate_artifact_error: report transfer exceeds limit' and not known_missing_path(err,output_path):
                raise RuntimeError('report artifact copy failed: '+err.decode(errors='replace'))
            if code == 0:
                try:
                    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as tar:
                        members = tar.getmembers()
                        if len(members) != 1 or members[0].name != Path(output_path).name:
                            raise ValueError('unexpected report archive shape')
                        item = members[0]
                        if item.issym() and setup.get('alias') == 'symlink':
                            expected_link = '/workspace/data/' + setup.get('alias_target','runs.json')
                            if item.linkname != expected_link:
                                raise ValueError('unexpected output alias target')
                            value = data_after.get(setup.get('alias_target','runs.json'))
                        elif item.isreg() and item.size <= 1024*1024:
                            value = tar.extractfile(item).read(1024*1024+1)
                        else:
                            raise ValueError('unsafe report artifact')
                    result['report_bytes'] = result['output_after'] = value
                except ValueError as exc:
                    result['stderr'] += '\nRejected report artifact: ' + str(exc)
                    result['execution_error'] = 'Rejected report artifact: ' + str(exc)
        except Exception as exc:
            result['infrastructure_error'] = type(exc).__name__ + ': ' + str(exc)
        finally:
            if cid:
                try:
                    cleanup_code, _, cleanup_error = command(['docker', 'rm', '-f', cid])
                    if cleanup_code:
                        raise RuntimeError(cleanup_error.decode(errors='replace'))
                except Exception as exc:
                    result['infrastructure_error'] = 'container cleanup failed: ' + str(exc)
        self.records.append(result)
        return result
