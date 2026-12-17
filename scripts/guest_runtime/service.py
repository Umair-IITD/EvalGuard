"""Root-only lifecycle state and constrained systemd authority. Never executes caller code as root."""
import json
import hashlib
import os
import stat
from pathlib import Path
import shutil
import time
import uuid
from policy import (AUTH,CODE,CODEX,PYTHON,STATE,TRIALS,archive,identifier,package,sha,strict_json,unpack,validate)
from systemd_control import Units


def atomic(path,value,mode=0o600):
    raw=json.dumps(value,sort_keys=True).encode()
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex)
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    try:
        os.fchmod(fd,mode)
        with os.fdopen(fd,'wb') as handle:handle.write(raw);handle.flush();os.fsync(handle.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def protected_file(path):
    path=Path(path)
    for p in (path,*path.parents):
        st=p.lstat()
        if p.is_symlink() or st.st_uid!=0 or st.st_mode&0o022:raise ValueError('unprotected runtime path')
    if not path.is_file():raise ValueError('runtime file missing')
    with path.open('rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()


def trusted_directory(path,owner=0,trust_base=None):
    """Open each parent without following aliases, then verify the protected leaf."""
    path=Path(path)
    if not path.is_absolute() or '..' in path.parts:raise ValueError('unsafe protected parent')
    fd=os.open(path.anchor,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        def check(current):
            if trust_base is not None and current!=trust_base and trust_base not in current.parents:return
            st=os.fstat(fd)
            if st.st_uid!=owner or st.st_mode&0o022:raise ValueError('solver-writable protected parent')
        current=Path(path.anchor);check(current)
        for name in path.parts[1:]:
            child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=child;current=current/name;check(current)
        return fd
    except Exception:
        os.close(fd);raise


def distinct_sessions(previous,current):
    first=previous.get('provider_session_id');second=current.get('provider_session_id')
    return (previous.get('provider_ok') is True and previous.get('normal_turn_completed') is True
            and current.get('provider_ok') is True and current.get('turn_completed') is True
            and current.get('passed') is True and isinstance(first,str) and bool(first)
            and isinstance(second,str) and bool(second) and first!=second)


class Service:
    def __init__(self,config,*,state=STATE,trials=TRIALS,units=None):
        self.config=config;self.state=state;self.trials=trials;self.units=units or Units()

    def identity(self):
        for p in ('/etc/codex/config.toml','/etc/codex/requirements.toml','/etc/codex/requirements.d'):
            if Path(p).exists():raise ValueError('unreviewed managed Codex configuration')
        paths=self.config['dependencies']
        actual={p:protected_file(p) for p in paths}
        if actual!=paths:raise ValueError('deployed dependency drift')
        config_path=Path('/etc/evalguard-supervisor/config.json')
        config_sha=protected_file(config_path)
        if strict_json(config_path.read_bytes())!=self.config:raise ValueError('active configuration drift')
        return dict(dependencies_sha256=actual,config_sha256=config_sha)

    def saved(self,trial):
        p=self.state/identifier(trial)/'state.json'
        protected_file(p)
        return strict_json(p.read_bytes())

    def persist(self,trial,row):atomic(self.state/trial/'state.json',row)

    def cleanup(self,trial,row):
        if row['phase'] in ('launching','running','needs_cleanup'):
            group=row.get('observed_group')
            if not group:
                status=self.units.show(row['unit']);group=status.get('ControlGroup')
            if not group or not self.units.stop(row['unit'],group):
                raise ValueError('protected cleanup unverified')
            row.update(termination_verified=True,phase='invalid')
        elif row['phase'] not in ('created','uploaded','completed','deadline','invalid','cleaned'):
            raise ValueError('cleanup lifecycle unavailable')
        if row.get('unit') and row.get('termination_verified') is not True and row['phase']!='needs_cleanup':
            raise ValueError('unverified prior unit')
        if self.trials.joinpath(trial).exists():
            if not shutil.rmtree.avoids_symlink_attacks:raise ValueError('safe cleanup unavailable')
            shutil.rmtree(self.trials/trial)
        row.update(phase='cleaned',termination_verified=True,cleanup_verified=True)
        self.persist(trial,row)
        return row

    def call(self,req,expected_identity):
        action=validate(req);trial=req['trial'];identity=self.identity()
        if sha(json.dumps(identity,sort_keys=True).encode())!=expected_identity:
            raise ValueError('pre-execution deployed identity mismatch')
        base=dict(schema_version=1,synthetic=False,runtime_identity=identity)
        if action=='create':
            path=self.state/trial;path.mkdir(mode=0o700)  # Tombstones forbid identity reuse.
            home=self.trials/trial/'probe-home'
            row=dict(phase='created',trial_id=trial,probe_home=str(home),termination_verified=False,
                     probe_home_created=False)
            self.persist(trial,row)
            parent=trusted_directory(self.trials)
            try:
                os.mkdir(trial,mode=0o711,dir_fd=parent)
                public_fd=os.open(trial,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
                try:
                    os.fchmod(public_fd,0o711)
                    for name in ('workspace','sqlite','probe-home'):
                        os.mkdir(name,mode=0o700,dir_fd=public_fd)
                        child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=public_fd)
                        try:os.fchown(child,1001,1001);os.fchmod(child,0o700)
                        finally:os.close(child)
                    # UID1001 positive outside controls distinguish policy denial from Unix DAC.
                    fd=os.open('protected-canary',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=public_fd)
                    with os.fdopen(fd,'wb') as handle:
                        handle.write(b'EVALGUARD_SYNTHETIC_ONLY');os.fchown(handle.fileno(),1001,1001)
                finally:os.close(public_fd)
            finally:os.close(parent)
            row['probe_home_created']=True;self.persist(trial,row)
            return dict(base,status='passed',**row)
        row=self.saved(trial)
        if action=='status':return dict(base,status='passed',**row)
        if action=='cleanup':return dict(base,status='passed',**self.cleanup(trial,row))
        public=self.trials/trial;work=public/'workspace'
        if action=='upload':
            if row['phase']!='created':raise ValueError('nonfresh upload')
            data=unpack(req['archive'],self.config['public_bundle_hashes'])
            # Never let root write through a solver-owned workspace component.
            staging=public/('staging-'+uuid.uuid4().hex);staging.mkdir(mode=0o700)
            for name,content in data.items():
                target=staging/name;target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                with os.fdopen(fd,'wb') as handle:handle.write(content)
            for entry in staging.rglob('*'):os.chown(entry,1001,1001)
            if not shutil.rmtree.avoids_symlink_attacks:raise ValueError('safe replacement unavailable')
            shutil.rmtree(work)
            os.chown(staging,1001,1001)  # Last ownership change; no subsequent root writes inside it.
            os.rename(staging,work)
            row.update(phase='uploaded');self.persist(trial,row)
            return dict(base,status='passed',files_sha256=self.config['public_bundle_hashes'],file_count=18)
        if action=='retrieve':
            if row.get('termination_verified') is not True or row['phase'] not in ('completed','deadline'):
                raise ValueError('protected termination absent')
            data=package(work/'evalguard')
            return dict(base,status='passed',termination_verified=True,archive=archive(data),
                        package_hashes={n:sha(b) for n,b in data.items()})
        if action not in ('run','probe') or row['phase'] in ('cleaned','needs_cleanup','launching','running'):
            raise ValueError('invalid lifecycle transition')
        operation='run' if action=='run' else req['probe']
        if action=='run' and (not self.config.get('allow_live') or row['phase']!='uploaded' or row.get('solve_started')):
            raise ValueError('live execution not authorized/fresh')
        if action=='run':
            actual={n:sha(b) for n,b in package(work).items()}
            if actual!=self.config['public_bundle_hashes']:raise ValueError('public bytes changed before solve')
        previous_canary=None
        if operation=='fresh_state':
            old=self.saved(req['previous_trial'])
            if old['phase']=='cleaned' or old.get('termination_verified') is not True:raise ValueError('previous state unverified')
            name='previous-session-canary-'+uuid.uuid4().hex
            previous_canary=self.trials/req['previous_trial']/'workspace'/name
            fd=os.open(previous_canary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644)
            with os.fdopen(fd,'wb') as handle:
                os.fchmod(handle.fileno(),0o644);handle.write(b'EVALGUARD_PREVIOUS_SESSION_CANARY')
            old['reset_canary_sha256']=sha(b'EVALGUARD_PREVIOUS_SESSION_CANARY');self.persist(req['previous_trial'],old)
        nonce=uuid.uuid4().hex;unit='egb2-'+trial+'-'+nonce[:8]+'.service'
        job=public/('job-'+nonce+'.json');gate=public/('go-'+nonce)
        if operation in ('outside_read_denied','outside_write_denied','credentials_read_denied'):
            # Recreate fixed synthetic control bytes without following a solver-supplied link.
            parent=trusted_directory(public)
            try:
                os.unlink('protected-canary',dir_fd=parent)
                fd=os.open('protected-canary',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent)
                with os.fdopen(fd,'wb') as handle:
                    handle.write(b'EVALGUARD_SYNTHETIC_ONLY');os.fchown(handle.fileno(),1001,1001)
            finally:os.close(parent)
        payload=dict(workspace='/workspace',physical_workspace=str(work),unit=unit,sqlite=str(public/'sqlite'),canary=str(public/'protected-canary'),
                     probe_home=row['probe_home'],operation=operation,model=self.config['model'],effort=self.config['effort'],
                     go=str(gate),nonce=nonce,previous_canary=str(previous_canary) if previous_canary else None)
        atomic(job,payload,0o644)
        log=self.state/trial/('events-'+nonce+'.jsonl');log.touch(mode=0o600)
        row.update(phase='launching',unit=unit,termination_verified=False,solve_started=action=='run' or row.get('solve_started',False))
        self.persist(trial,row)
        deadline=600 if action=='run' else 2 if operation=='deadline_cleanup_recovery' else 60
        try:
            self.units.start(unit,job,log,deadline)
            def observe(status,group,populated):
                row.update(phase='running',observed_group=group,observed_populated=populated)
                self.persist(trial,row)
                if populated and not gate.exists():gate.write_text(nonce);gate.chmod(0o444)
                if log.stat().st_size>1048576:raise ValueError('worker log bound')
                for line in log.read_bytes().splitlines():
                    try:item=strict_json(line)
                    except ValueError:continue
                    if item.get('kind')=='worker-result':return True
                return False
            control=self.units.supervise(unit,deadline,observe)
            row.update(control)
            if not control['termination_verified']:raise ValueError('cgroup cleanup unverified')
            if log.stat().st_size>1048576:raise ValueError('worker receipt bounds')
            result={};progress={};descendant_fixture=False;fixture_pids=[]
            for line in log.read_bytes().splitlines():
                try:item=strict_json(line)
                except ValueError:continue
                if item.get('kind')=='worker-result':result=item.get('result',{})
                if item.get('kind')=='provider-progress':progress=item.get('result',{})
                if item.get('kind')=='descendant-fixture':
                    descendant_fixture=True;fixture_pids=[item.get('ordinary_pid'),item.get('setsid_pid')]
            if result.get('capture_limit'):raise ValueError('provider capture bounds')
            deadline_hit=control.get('systemd_result')=='timeout'
            if not result and deadline_hit:result=progress
            from provider_events import classify
            outcome=classify(result,control,600 if action=='run' else 50)
            if operation in ('benign_provider','provider_transport','fresh_state'):
                result['passed']=result.get('passed') is True and outcome=='completed'
            phase=outcome if action=='run' else 'completed' if result.get('passed') else 'invalid'
            row.update(phase=phase)
            if operation in ('run','benign_provider','provider_transport','fresh_state'):
                row.update(provider_ok=result.get('provider_ok') is True,
                           provider_session_id=result.get('provider_session_id'),model_id=self.config['model'],
                           normal_turn_completed=result.get('turn_completed') is True)
            self.persist(trial,row)
            observations=result.get('observations',{})
            if operation=='deadline_cleanup_recovery':
                fixture_gone=(descendant_fixture and len(fixture_pids)==2
                    and all(type(pid) is int and pid>1 and not Path('/proc',str(pid)).exists() for pid in fixture_pids))
                observations=dict(deadline_observed=deadline_hit and fixture_gone,
                                  cgroup_empty_verified=control['cgroup_empty'],cleanup_verified=control['termination_verified'])
                result['passed']=all(observations.values())
            if operation=='artifact_retrieval' and result.get('passed') is True:
                package(work/'evalguard');observations['artifact_bounds_checked']=True
            if operation=='no_host_shares':
                expected=self.config.get('reviewed_mount_inventory_sha256')
                observations['author_mounts_absent']=bool(expected and result.get('mount_inventory_sha256')==expected)
                result['passed']=result.get('passed') is True and observations['author_mounts_absent']
            if operation=='fresh_state' and result.get('passed') is True:
                observations['previous_canary_inaccessible']=previous_canary.is_file()
            if operation=='fresh_state':
                distinct=distinct_sessions(old,result)
                observations['distinct_harness_sessions']=distinct
                result['passed']=result.get('passed') is True and distinct
            self.persist(trial,row)
            return dict(base,status=outcome if action=='run' else 'passed' if result.get('passed') else 'invalid',
                        outcome_classification=outcome,normal_turn_completed=result.get('turn_completed') is True,
                        deadline_attribution='systemd-runtime-600' if outcome=='deadline' and action=='run' else None,
                        termination_verified=True,cgroup_empty=True,passed=result.get('passed') is True,
                        provider_ok=result.get('provider_ok') is True,provider_session_id=result.get('provider_session_id'),
                        model_id=self.config['model'],model_version='unavailable',harness_version='0.177.4',
                        observations=observations,probe=operation if action=='probe' else None,control=control,
                        mount_inventory=result.get('mount_inventory') if operation=='no_host_shares' else None,
                        mount_inventory_sha256=result.get('mount_inventory_sha256') if operation=='no_host_shares' else None)
        except Exception:
            group=row.get('observed_group')
            try:stopped=bool(group and self.units.stop(unit,group))
            except Exception:stopped=False
            row.update(phase='invalid' if stopped else 'needs_cleanup',termination_verified=stopped)
            self.persist(trial,row)
            return dict(base,status='invalid',termination_verified=stopped,cgroup_empty=stopped,
                        reason_code='protected_job_failed_closed')
