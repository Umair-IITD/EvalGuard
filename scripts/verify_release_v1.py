"""Bounded offline release validation. No Docker, SSH, provider or candidate execution."""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from calibration_protocol import (aggregate, create_freeze, fingerprint, verify_grade,
                                  solution_hashes, current_identity)
from calibration_state import validate_freeze, validate_vm_preflight, bundle_hashes
from export_solver_bundle import export as public_export
from release_inventory_v1 import verify_inventory, exposure_scan, import_check, digest

ROOT=Path(__file__).resolve().parents[1]
EXPECTED_ID='f912a2d39b498e5c7678853db06852602444d8074f8bdca277ea7b248efc1a9d'
EXPECTED_SHA='f4c724002dada69f177fb7fa04d32309e8f93768f19c5520277a94eaf2076f7f'
PUBLIC_SHA='47af6a683f438e986bae43e0b2bdd41d65d32328da0955f93d596ffae22ad41f'


def load(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def verify():
    if sys.flags.optimize:raise RuntimeError('release verification requires assertions enabled; do not use Python -O')
    manifest=verify_inventory(ROOT);names=[x['path'] for x in manifest['files']]
    scan=exposure_scan(ROOT,names);assert not scan['credential_findings']
    imports=import_check(ROOT,names)
    context=load(ROOT/'release/RELEASE_CONTEXT.json')
    freeze=ROOT/'quality_control/phase3_remediation/final-freeze.json'
    assert digest(freeze)==EXPECTED_SHA
    f=load(freeze);assert f['freeze_id']==EXPECTED_ID
    checks=ROOT/context['runtime_checks'];vm=ROOT/context['vm_preflight']
    # Scratch is new, outside release; stdlib generated path only. No solver sees it.
    with tempfile.TemporaryDirectory(prefix='evalguard-release-offline-') as temp:
        public=Path(temp)/'public';p=public_export(public)
        assert p['file_count']==18 and fingerprint(p['files_sha256'])==PUBLIC_SHA
        validate_freeze(freeze,public,checks)
        validate_vm_preflight(vm,f,context['recorded_vm_config_fingerprint'])
        q=ROOT/'quality_control/phase3_remediation'
        recreated=create_freeze(f['identity']['image_id'],
            [q/'baseline-a/results.json',q/'baseline-b/results.json'],
            [q/'oracle-a/results.json',q/'oracle-b/results.json'],
            [q/'solved-c/apply.json',q/'solved-d/apply.json'],
            public,checks,Path(temp)/'recreated-freeze.json')
        assert recreated==f
    summary=aggregate(freeze,ROOT/'evaluation/trial_manifest.json')
    assert summary==load(ROOT/'evaluation/calibration-summary.json')
    report=load(ROOT/'evaluation/model_summary.json');group=report['groups'][0]
    assert summary['groups'][0]['valid_attempts']==summary['groups'][0]['successes']==5
    assert group['valid_attempts']==group['successes']==5
    z=1.959963984540054;n=5;c=5;p=c/n;den=1+z*z/n
    middle=(p+z*z/(2*n))/den;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    assert group['wilson_95_percent_interval']==[max(0,middle-half),min(1,middle+half)]
    trials=load(ROOT/'evaluation/trial_manifest.json')['trials'];rows=[]
    for trial in trials:
        base=ROOT/'evaluation/runs'/trial['run_id']
        package=bundle_hashes(base/'candidate/evalguard')
        assert package==trial['package_hashes']==load(base/'collection.json')['package_hashes']
        grade=verify_grade(base/'grade/results.json',f['identity'],package,1,full=True)
        assert load(base/'cleanup.json')['cleanup_verified'] is True
        control=load(base/'grade-supervision.json')
        assert control['worker_termination_verified'] is True and control['container_cleanup_verified'] is True
        rows.append(dict(run_id=trial['run_id'],reward=grade['benchmark_reward'],cases=grade['executed_case_count']))
    # Static original/release metadata relationship; no Harbor lifecycle inference.
    metadata=load(ROOT/'release/METADATA_RECONCILIATION.json')
    original=ROOT/'tasks/eval-comparability-repair/task.toml';derivative=ROOT/'release/task.release.toml'
    assert digest(original)==metadata['original_sha256'] and digest(derivative)==metadata['release_sha256']
    old=tomllib.loads(original.read_text(encoding='utf-8'));new=tomllib.loads(derivative.read_text(encoding='utf-8'))
    expected=json.loads(json.dumps(old));expected['metadata']['status']=metadata['release_status']
    expected['verifier']['timeout_sec']=1800.0;assert new==expected
    mutations=load(ROOT/'quality_control/phase3/mutation-results.json')
    mutant_ids={f'B{n:02}' for n in range(1,11)}
    assert set(mutations)==mutant_ids|{'id_only_adversary','shortcut'}
    assert all(mutations[k]['killed'] is True and not mutations[k]['infrastructure_errors'] for k in mutant_ids)
    for name in mutant_ids:
        raw=load(ROOT/f'quality_control/phase3/mutations/{name}/results.json')
        assert not raw['infrastructure_errors'] and any(c.get('passed') is False for c in raw['cases'])
    cli=[]
    for script in ('trusted_grade','phase3_validation','reproduce_probes','export_solver_bundle','calibration_protocol'):
        argv=[sys.executable,'-B',str(ROOT/'scripts'/ (script+'.py')),'--help']
        r=subprocess.run(argv,capture_output=True,text=True,timeout=15)
        assert r.returncode==0,(script,r.returncode)
        cli.append(dict(script=script,exit_code=r.returncode,help_sha256=hashlib.sha256(r.stdout.encode()).hexdigest()))
    return dict(status='passed',offline=True,file_count=manifest['file_count'],
        inventory_sha256=digest(ROOT/'SUBMISSION_INVENTORY.json'),freeze_id=f['freeze_id'],
        freeze_file_sha256=digest(freeze),original_freeze_reconstructed_identically=True,
        validate_freeze=True,validate_vm_preflight=True,
        vm_scope='Frozen recorded fingerprint/evidence binding only; no current machine-specific SSH/config recomputation or live VM check',
        public_file_count=18,public_bundle_fingerprint=PUBLIC_SHA,imports=imports,
        exposure=scan,aggregate=summary,trials=rows,metadata_difference_validated=True,
        historical_mutants_detected=10,cli_checks=cli,
        fresh_docker_reproduction=False,new_provider_requests=False,
        candidate_modules_executed_on_host=False,
        limitation='Fresh baseline/oracle Docker reproduction is deferred to Phase 5B; historical receipts are validated offline')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise FileExistsError('fresh verification output required')
    # Keep results outside package to avoid modifying its inventory during validation.
    if a.out.resolve()==ROOT or ROOT in a.out.resolve().parents:
        raise ValueError('write verification outside the immutable release folder')
    result=verify();a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('status','file_count','freeze_id','public_file_count','fresh_docker_reproduction')}))
