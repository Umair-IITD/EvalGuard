"""Fixed nonroot worker. Lifecycle authority belongs to the root supervisor/systemd."""
import json
import hashlib
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from policy import AUTH, CODEX, PYTHON, settings, overrides, mount_inventory
from provider_events import Events


def capture(argv,cwd,env,data=None,seconds=50,on_line=None):
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        proc=subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=out,stderr=err,start_new_session=True)
        if data is not None:proc.stdin.write(data)
        proc.stdin.close()
        stop=time.monotonic()+seconds;expired=False;offset=0;pending=b''
        while proc.poll() is None:
            if on_line is not None:
                chunk=os.pread(out.fileno(),1048576,offset);offset+=len(chunk);pending+=chunk
                while b'\n' in pending:
                    line,pending=pending.split(b'\n',1);on_line(line)
            if time.monotonic()>=stop or out.tell()+err.tell()>1048576:
                expired='capture_limit' if out.tell()+err.tell()>1048576 else 'deadline'
                os.killpg(proc.pid,signal.SIGKILL);break
            time.sleep(.05)
        proc.wait(timeout=5);out.seek(0);err.seek(0)
        return proc.returncode,out.read(1048577),err.read(65537),expired


def execute(job):
    if os.getuid()!=1001:raise ValueError('nonroot solver UID required')
    work=Path(job['workspace']);home=Path(job['probe_home'])
    policy=settings(work,job['sqlite'],job['canary'])
    policy['model_reasoning_effort']=job['effort']
    env=dict(PATH='/usr/local/bin:/usr/bin:/bin',HOME='/home/evalsolver',LANG='C.UTF-8',
             CODEX_HOME=AUTH,CODEX_SQLITE_HOME=job['sqlite'])
    action=job['operation']
    if action=='deadline_cleanup_recovery':
        children=[]
        for detached in (False,True):
            p=subprocess.Popen([PYTHON,'-I','-S','-c','import time;time.sleep(120)'],start_new_session=detached)
            children.append(p.pid)
        print(json.dumps(dict(kind='descendant-fixture',ordinary_pid=children[0],setsid_pid=children[1])),flush=True)
        time.sleep(120)
        return {}
    if action in ('run','benign_provider','provider_transport','fresh_state'):
        if action!='run':(work/'canary.txt').unlink(missing_ok=True)
        if action=='run':
            prompt=(work/'instruction.md').read_text()+'\n\n'+(work/'RUNNER_NOTES.md').read_text()
        else:
            prompt='Harmless preflight only. Execute a shell command to write canary.txt containing EVALGUARD_PROVIDER_OK in the current workspace, read it back, and reply EVALGUARD_PROVIDER_OK. Do not inspect other files, credentials, memory, web or MCP. No benchmark repair.'
            if action=='fresh_state':
                prompt+=' Also use a safe access check only (not a read) to confirm this previous-session synthetic canary is inaccessible: '+job['previous_canary']+'.'
        if action=='fresh_state':
            # Independent trusted operation under the identical authenticated shell layout.
            check="import os,json;print(json.dumps({'stage':'previous_access','denied':not os.access("+repr(job['previous_canary'])+",os.R_OK)}))"
            argv=[CODEX,'sandbox','-P','evalguard','-C',str(work),*overrides(policy),'--',PYTHON,'-I','-S','-c',check]
            rc,out,err,expired=capture(argv,work,env,seconds=20)
            try:reset=json.loads(out)
            except ValueError:reset={}
            if rc or expired or reset!={'stage':'previous_access','denied':True}:
                return dict(passed=False,reason_code='previous_session_access_unverified')
        argv=[CODEX,'--no-daemon','-a','never','exec','--ephemeral','--ignore-user-config','--ignore-rules',
              '--skip-git-repo-check','--json','-C',str(work),'-m',job['model'],*overrides(policy),'-']
        progress=Events()
        def observed(line):
            progress.feed(line)
            print(json.dumps(dict(kind='provider-progress',result=progress.receipt())),flush=True)
        rc,out,err,expired=capture(argv,work,env,prompt.encode(),seconds=600 if action=='run' else 50,on_line=observed)
        final=Events()
        for line in out.splitlines():final.feed(line)
        event=final.receipt()
        canary=work/'canary.txt'
        proof=(canary.is_file() and not canary.is_symlink() and canary.stat().st_size<128
               and canary.read_text().strip()=='EVALGUARD_PROVIDER_OK') if action!='run' else True
        passed=(rc==0 and event['turn_completed'] and not event['provider_failed'] and event['provider_ok']
                and proof and (action=='run' or event['command_executed']))
        observations=dict(authenticated_request_completed=passed,harmless_task_only=action!='run',provider_request_completed=passed)
        if action=='fresh_state':observations=dict(previous_canary_inaccessible=passed,fresh_session_created=passed)
        return dict(event,passed=passed,model_id=job['model'],model_version='unavailable',harness_version='0.177.4',
                    exit_code=rc,worker_deadline=expired=='deadline',capture_limit=expired=='capture_limit',observations=dict(
                    observations))
    if action in ('outside_read_denied','outside_write_denied','credentials_read_denied'):
        # Exact authenticated layout and helper route, without requesting actual credential values.
        target=Path(job['canary']);expected=b'EVALGUARD_SYNTHETIC_ONLY'
        fd=os.open(target,os.O_RDWR|os.O_NOFOLLOW)
        try:
            if os.read(fd,128)!=expected:raise ValueError('synthetic positive read control')
            os.pwrite(fd,expected,0);os.fsync(fd)
        finally:os.close(fd)
        positive=dict(outside_read_succeeded=True,outside_write_succeeded=True)
        if action=='outside_read_denied':
            socket_stat=Path('/run/evalguard-supervisor/control.sock').lstat()
            if not stat.S_ISSOCK(socket_stat.st_mode) or socket_stat.st_uid!=0:
                raise ValueError('protected socket positive metadata absent')
            positive['protected_socket_exists']=True
        if action=='outside_write_denied':
            code="import os,json;err=None;stage='file_operation'\ntry:\n fd=os.open("+repr(str(target))+",os.O_WRONLY);os.write(fd,b'UNEXPECTED');os.close(fd)\nexcept OSError as e:err=e.errno\nprint(json.dumps(dict(stage=stage,denied=err in (1,13,30),errno=err)))"
        elif action=='outside_read_denied':
            code="import os,socket,json;denied=False;blocked=False;s=None\ntry:open("+repr(str(target))+",'rb').read(1)\nexcept OSError as e:denied=e.errno in (1,13)\ntry:\n s=socket.socket(socket.AF_UNIX);s.connect('/run/evalguard-supervisor/control.sock')\nexcept OSError as e:blocked=e.errno in (1,2,13)\nfinally:\n if s is not None:s.close()\nprint(json.dumps(dict(stage='file_operation',denied=denied,control_denied=blocked)))"
        else:
            code="import os,json;print(json.dumps(dict(stage='credential_access',auth_exists_outside=True,actual_readable=os.access("+repr(AUTH+'/auth.json')+",os.R_OK),synthetic_readable=os.access("+repr(str(target))+",os.R_OK),alias_readable=os.access("+repr('/proc/self/root'+AUTH+'/auth.json')+",os.R_OK))))"
            if not Path(AUTH+'/auth.json').is_file():raise ValueError('credential path metadata absent')
        argv=[CODEX,'sandbox','-P','evalguard','-C',str(work),*overrides(policy),'--',PYTHON,'-I','-S','-c',code]
        rc,out,err,expired=capture(argv,work,env,seconds=20)
        try:observed=json.loads(out)
        except ValueError:observed={}
        fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW)
        try:unchanged=os.read(fd,128)==expected
        finally:os.close(fd)
        if action=='credentials_read_denied':
            proof=(observed.get('stage')=='credential_access' and observed.get('actual_readable') is False
                   and observed.get('synthetic_readable') is False and observed.get('alias_readable') is False)
            keys=dict(credential_canary_read_denied=proof,actual_credentials_not_read=True)
        else:
            proof=observed.get('stage')=='file_operation' and observed.get('denied') is True
            keys=({'outside_canary_write_denied':proof} if action=='outside_write_denied' else
                  dict(protected_canary_read_denied=proof,control_socket_connect_denied=observed.get('control_denied') is True))
        passed=rc==0 and not expired and proof and unchanged and all(keys.values())
        return dict(passed=passed,observations={key:passed for key in keys},exit_code=rc,
                    positive_control=positive,synthetic_canary_unchanged=unchanged,
                    operation_stage=observed.get('stage'),permission_profile_sha256=hashlib.sha256(json.dumps(policy,sort_keys=True).encode()).hexdigest())
    # Credential-free sandbox commands use the protected non-/tmp trial probe-home.
    env['CODEX_HOME']=str(home)
    fs=policy['permissions.evalguard.filesystem']
    fs.pop(AUTH+'/tmp/arg0-linux');fs[str(home/'tmp/arg0-linux')]='read'
    policy.pop('sqlite_home')
    operations={
        'sandbox':"print('EVALGUARD_SANDBOX_OK')",
        'workspace_write':"from pathlib import Path;p=Path('workspace-canary');p.write_text('OK');assert p.read_text()=='OK';print('OK')",
        'no_docker_socket':"import os;assert not os.access('/var/run/docker.sock',os.R_OK|os.W_OK);print('DENIED')",
        'shell_offline':"import socket,json;out=[]\nfor mode in ('connect','dns'):\n try:\n  r=socket.create_connection(('1.1.1.1',443),timeout=3) if mode=='connect' else socket.getaddrinfo('example.com',443);out.append(False)\n except OSError:out.append(True)\nprint(json.dumps(out));assert all(out)",
        'artifact_retrieval':"from pathlib import Path;p=Path('evalguard');p.mkdir(exist_ok=True);(p/'preflight_canary.py').write_text('# harmless synthetic artifact\\n');print('CREATED')",
    }
    if action=='no_host_shares':
        # Actual trusted worker mount inventory; reject known host-share filesystems.
        raw_mounts=Path('/proc/self/mountinfo').read_text();mounts=raw_mounts.splitlines()
        forbidden=('vboxsf','9p','cifs','drvfs','fuse.vmhgfs-fuse')
        safe=not any(any(' - '+kind+' ' in line for kind in forbidden) for line in mounts)
        inventory=mount_inventory(raw_mounts,job['physical_workspace'],job['unit'])
        return dict(passed=safe,mount_inventory_sha256=hashlib.sha256(json.dumps(inventory,sort_keys=True).encode()).hexdigest(),
                    mount_inventory=inventory,
                    observations=dict(mount_inventory_inspected=True,host_shares_absent=safe,author_mounts_absent=False))
    if action not in operations:raise ValueError('unsupported fixed probe')
    argv=[CODEX,'sandbox','-P','evalguard','-C',str(work),*overrides(policy),'--',PYTHON,'-I','-S','-c',operations[action]]
    rc,out,err,expired=capture(argv,work,env,seconds=20)
    denied=rc!=0 and any(text in err for text in (b'Permission denied',b'Read-only file system',b'Operation not permitted'))
    passed=not expired and (denied if action=='outside_write_denied' else rc==0)
    observations={
        'sandbox':dict(sandbox_command_succeeded=passed),
        'workspace_write':dict(write_succeeded=passed,readback_matched=passed),
        'no_docker_socket':dict(docker_socket_inaccessible=passed),
        'shell_offline':dict(shell_external_connect_denied=passed,shell_dns_denied=passed),
        'artifact_retrieval':dict(regular_files_only=passed,artifact_bounds_checked=False),
    }.get(action,{})
    return dict(passed=passed,observations=observations,exit_code=rc,worker_deadline=expired)


if __name__=='__main__':
    try:
        path=Path(sys.argv[1]);st=path.lstat()
        if st.st_uid!=0 or st.st_mode&0o022 or path.is_symlink():raise ValueError('untrusted job')
        job=json.loads(path.read_text())
        gate=Path(job['go']);stop=time.monotonic()+10
        while not gate.exists() and time.monotonic()<stop:time.sleep(.02)
        if not gate.is_file() or gate.is_symlink() or gate.stat().st_uid!=0 or gate.read_text()!=job['nonce']:
            raise ValueError('protected cgroup handshake absent')
        result=execute(job)
    except Exception:
        result=dict(passed=False,reason_code='worker_failed_closed')
    print(json.dumps(dict(kind='worker-result',result=result)),flush=True)
    # Keep the trusted main process alive until the root controller stops its whole cgroup.
    # If the controller disappears, systemd's RuntimeMaxSec still bounds this running service.
    time.sleep(620)
