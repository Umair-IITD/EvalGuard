"""Review fresh EXTERNAL Docker evidence; historical trusted_path is unchanged."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from calibration_protocol import current_identity, hashes, load, solution_hashes
from execution_policy import summarize_cases, control_errors
from trusted_grade import ROOT, TRUSTED_TEST


def require(value,message):
    if not value:raise ValueError(message)


def verify_grade_external(evidence,package,image,kind):
    evidence=Path(evidence).resolve();package=Path(package).resolve()
    identity=current_identity(image)
    frozen=load(ROOT/'quality_control/phase3_remediation/final-freeze.json')
    require({k:v for k,v in identity.items() if k!='image_id'}==
            {k:v for k,v in frozen['identity'].items() if k!='image_id'},'calibrated source/inventory drift')
    r=load(evidence/'results.json');scope=r['suite_scope']
    for key in ('image_id','inventory_sha256','verifier_hashes','runner_hashes'):
        require(r.get(key)==identity[key],'fresh grade identity mismatch: '+key)
    require(r['effective_timeout_seconds']==30 and r['workers']==4 and r['batch_size']==8,'execution settings changed')
    actual=hashes(package);require(actual==r['package_hashes'],'fresh package hash mismatch')
    if kind in ('baseline','oracle'):
        require(r.get('case_filter') is None,'filtered benchmark receipt')
        require(scope==('staged' if kind=='baseline' else 'full'),'incorrect requested scope')
        require(actual==frozen['starter_package_hashes' if kind=='baseline' else 'reference_package_hashes'],'source package changed')
        expected=identity['case_ids']
    else:
        require(scope=='diagnostic','shortcut must be diagnostic')
        sys.path.insert(0,str(TRUSTED_TEST.parent))
        try:
            spec=importlib.util.spec_from_file_location('trusted_case_metadata',TRUSTED_TEST)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            expected=module.case_ids(r['case_filter'])
        finally:sys.path.pop(0)
    summary=summarize_cases(expected,r['cases'],r['executions'],scope,r.get('infrastructure_errors',[]))
    for key in summary:require(summary[key]==r.get(key),'case accounting mismatch: '+key)
    require(not summary['infrastructure_errors'],'fresh runtime infrastructure error')
    require(len(r['cases'])==r['case_count'] and sum(c['passed'] for c in r['cases'])==r['passed_count'],'case count mismatch')
    for execution in r['executions']:
        for stage in ('prestart_security_controls','security_controls'):
            require(not control_errors(execution.get(stage,{}),image),'execution controls mismatch')
    verdict={c['case_id']:c['passed'] for c in r['cases']}
    if kind=='baseline':
        require(r['authoritative'] and r['status']=='failure' and r['benchmark_reward']==0,'baseline must fail authoritatively')
        require(verdict.get('V01-public') is False and verdict.get('V02-public') is True,'main/clean baseline behavior wrong')
        require(r['executed_case_count']==8 and r['passed_count']==3,'unexpected deterministic baseline pattern')
        reward='0'
    elif kind=='oracle':
        require(r['authoritative'] and r['status']=='success' and r['benchmark_reward']==1,'oracle must succeed authoritatively')
        require(r['full_suite_completed'] and r['expected_case_count']==r['executed_case_count']==r['passed_count']==469,'incomplete oracle')
        reward='1'
    else:
        require(not r['authoritative'] and r['benchmark_reward'] is None and r['diagnostic_reward']==0,'diagnostic authority/reward wrong')
        require(verdict.get('V01-public') is True and verdict.get('V02-public') is True,'shortcut public fixtures did not pass')
        require(any(not passed for name,passed in verdict.items() if name not in ('V01-public','V02-public')),'shortcut not rejected on unseen input')
        require((evidence/'diagnostic_reward.txt').read_text().strip()=='0','diagnostic reward file disagrees')
        reward='0'
    require((evidence/'reward.txt').read_text().strip()==reward,'reward file mismatch')
    return dict(status='passed',kind=kind,image_id=image,case_count=r['executed_case_count'],
                passed_count=r['passed_count'],benchmark_reward=r['benchmark_reward'],
                full_suite_completed=r['full_suite_completed'],execution_controls_verified=len(r['executions']),
                failed_cases=[c for c in r['cases'] if not c['passed']],
                historical_calibration_modified=False,candidate_code_executed_on_host=False)


def verify_apply_external(receipt,package,image):
    r=load(receipt);f=load(ROOT/'quality_control/phase3_remediation/final-freeze.json')
    require(r['image_id']==image and r['solve_exit']==0 and r['stale_package_file_removed'] is True,'actual solve application failed')
    require(r['package_hashes']==hashes(Path(package))==f['reference_package_hashes'],'applied reference package mismatch')
    require(r['solution_hashes']==solution_hashes(),'original solution payload changed')
    return dict(status='passed',solve_exit=0,stale_package_file_removed=True,container_id=r['container_id'],
                package_hashes=r['package_hashes'],actual_solve_execution=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kind',choices=['baseline','oracle','shortcut','apply'],required=True)
    p.add_argument('--evidence',type=Path,required=True);p.add_argument('--package',type=Path,required=True)
    p.add_argument('--image',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise FileExistsError('fresh external review output required')
    result=verify_apply_external(a.evidence,a.package,a.image) if a.kind=='apply' else verify_grade_external(a.evidence,a.package,a.image,a.kind)
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('failed_cases','package_hashes')}))
