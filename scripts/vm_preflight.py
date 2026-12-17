"""Actual VM preflight. No connection occurs until explicitly called/configured."""
import argparse
import json
import tempfile
import uuid
from pathlib import Path
from vm_solver_transport import VMConfig, Transport

REQUIRED = ('runtime','nonroot','sandbox','benign_provider','workspace_write',
            'outside_read_denied','outside_write_denied','deadline_cleanup_recovery','credentials_read_denied','fresh_state',
            'no_host_shares','no_docker_socket','shell_offline',
            'provider_transport','public_bundle','artifact_retrieval','cleanup')
PROBES = tuple(x for x in REQUIRED if x not in
               ('runtime','nonroot','public_bundle','cleanup','artifact_retrieval'))


def preflight(config, transport=None, public_bundle=None, public_hashes=None):
    injected=transport is not None
    transport=transport or Transport(config)
    runtime={}
    checks={n:{'passed':False,'reason':'Actual behavior unproved'} for n in REQUIRED}
    metadata={};trial=None;second=None;step='runtime'
    try:
        runtime=transport.check_connection()
        checks['runtime']={'passed':runtime.get('status')=='passed' and runtime.get('os')=='linux'
                          and runtime.get('synthetic') is False
                          and runtime.get('harness_version')==config.codex_version, 'evidence':runtime}
        checks['nonroot']={'passed':runtime.get('status')=='passed' and
                          type(runtime.get('uid')) is int and runtime['uid']>0,
                          'evidence':{'uid':runtime.get('uid')}}
        if not (checks['runtime']['passed'] and checks['nonroot']['passed']):
            raise ValueError('runtime prerequisite failed')
        step='public_bundle'
        trial=transport.create_trial('preflight-'+uuid.uuid4().hex)
        if trial.get('status')!='passed' or trial.get('synthetic') is not False:
            raise ValueError('fresh workspace failed')
        if public_bundle is None or public_hashes is None or len(public_hashes)!=18:
            raise ValueError('exact public bundle required')
        receipt=transport.upload_bundle(trial,public_bundle,public_hashes)
        checks['public_bundle']={'passed':receipt.get('status')=='passed'
            and receipt.get('synthetic') is False and receipt.get('files_sha256')==public_hashes,
            'evidence':receipt}
        if not checks['public_bundle']['passed']: raise ValueError('transfer prerequisite failed')
        for name in PROBES:
            step=name
            active=trial
            if name=='fresh_state':
                second=transport.create_trial('preflight-'+uuid.uuid4().hex)
                if (second.get('status')!='passed' or second.get('synthetic') is not False
                        or second.get('trial_id')==trial.get('trial_id')):
                    raise ValueError('independent second session required')
                transfer=transport.upload_bundle(second,public_bundle,public_hashes)
                if transfer.get('status')!='passed' or transfer.get('files_sha256')!=public_hashes:
                    raise ValueError('second session transfer failed')
                active=second
            receipt=transport.probe(active,name,previous_trial=trial['trial_id']) if name=='fresh_state' else transport.probe(active,name)
            if name=='fresh_state':
                receipt=dict(receipt,independently_created_trial_ids=[trial['trial_id'],second['trial_id']])
            checks[name]={'passed':valid_probe(receipt,name,config),'evidence':receipt}
            if name=='benign_provider':
                metadata=receipt
                checks[name]['passed'] &= receipt.get('provider_ok') is True and bool(receipt.get('provider_session_id'))
            if name=='fresh_state':
                first_id=metadata.get('provider_session_id');second_id=receipt.get('provider_session_id')
                checks[name]['passed'] &= (receipt.get('provider_ok') is True and isinstance(first_id,str)
                    and bool(first_id) and isinstance(second_id,str) and bool(second_id) and first_id!=second_id)
            if not checks[name]['passed']: raise ValueError('required probe failed')
        step='artifact_retrieval'
        proof=transport.probe(trial,step)
        if not valid_probe(proof,step,config): raise ValueError('artifact proof failed')
        with tempfile.TemporaryDirectory() as tmp:
            receipt=transport.retrieve_candidate(trial,Path(tmp)/'candidate')
        checks[step]={'passed':receipt.get('status')=='passed' and receipt.get('synthetic') is False
            and receipt.get('termination_verified') is True and bool(receipt.get('package_hashes')),
            'evidence':receipt,'probe_evidence':proof}
    except Exception as exc:
        checks[step]['passed']=False
        checks[step]['reason']='Operational prerequisite/probe failed: '+type(exc).__name__
    finally:
        if second is not None and second.get('trial_id'):
            try:
                extra=transport.cleanup(second)
                if not (extra.get('synthetic') is False and extra.get('status')=='passed'
                        and extra.get('termination_verified') is True and extra.get('cleanup_verified') is True):
                    checks['fresh_state']['passed']=False
                checks['fresh_state']['second_cleanup']=extra
            except Exception:
                checks['fresh_state']['passed']=False
        if trial is not None and trial.get('trial_id'):
            try:
                receipt=transport.cleanup(trial)
                checks['cleanup']={'passed':receipt.get('status')=='passed' and receipt.get('synthetic') is False
                    and receipt.get('termination_verified') is True and receipt.get('cleanup_verified') is True,
                    'evidence':receipt}
            except Exception as exc:
                checks['cleanup']={'passed':False,'reason':'Cleanup unverified: '+type(exc).__name__}
    return blocked(config,checks,runtime,metadata,injected)


def valid_probe(receipt,name,config):
    from vm_guest import PROBE_OBSERVATIONS
    observations=receipt.get('observations',{})
    required=set(PROBE_OBSERVATIONS[name]);allowed=required
    # The fixed provider worker reports the same three measured facts for both
    # benign/provider-transport operations. Do not reject these known extra facts.
    if name in ('benign_provider','provider_transport'):
        allowed=required|{'authenticated_request_completed','harmless_task_only','provider_request_completed'}
    return (receipt.get('status')=='passed' and receipt.get('passed') is True
            and receipt.get('synthetic') is False and receipt.get('termination_verified') is True
            and receipt.get('probe')==name and receipt.get('model_id')==config.model
            and receipt.get('harness_version')==config.codex_version
            and required<=set(observations)<=allowed
            and all(value is True for value in observations.values()))


def blocked(config,checks,runtime,metadata,injected):
    passed=not injected and all(c['passed'] for c in checks.values())
    return dict(status='passed' if passed else 'blocked',synthetic=injected,
                config_sha256=config.fingerprint(),solver_transport_verified=passed,
                solver_isolation_verified=passed,model_id=metadata.get('model_id',config.model),
                model_version=metadata.get('model_version','unavailable'),
                harness_version=runtime.get('harness_version','unavailable'),
                runtime_identity_sha256=__import__('calibration_protocol').fingerprint(runtime.get('interpreter_identity',{})),
                checks=checks,
                reason=None if passed else 'Actual required behavioral evidence incomplete or failed')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--vm-config',required=True,type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--public-bundle',type=Path)
    p.add_argument('--public-hashes',type=Path)
    a=p.parse_args()
    if a.out.exists(): p.error('fresh evidence destination required')
    config=VMConfig.from_dict(json.loads(a.vm_config.read_text(encoding='utf-8-sig')))
    hashes=None if a.public_hashes is None else json.loads(a.public_hashes.read_text(encoding='utf-8-sig'))
    if hashes is not None:hashes=hashes.get('files_sha256',hashes)
    receipt=preflight(config,public_bundle=a.public_bundle,public_hashes=hashes)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(receipt,sort_keys=True,indent=2),encoding='utf-8')
    print(json.dumps({'status':receipt['status'],'receipt':str(a.out)}))
    return 0 if receipt['status']=='passed' else 2


if __name__=='__main__':
    raise SystemExit(main())

