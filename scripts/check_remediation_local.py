"""Author-side local tests, not Docker or model calibration. Only inspected reference/starter execute."""
import copy
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
from unittest.mock import patch
from execution_policy import (DEFAULT_CASE_TIMEOUT_SECONDS, control_errors, abnormal_exit,
                              signal_style_exit, known_missing_path, summarize_cases)
import trusted_grade
ROOT=pathlib.Path(__file__).resolve().parents[1]; TASK=ROOT/'tasks/eval-comparability-repair'
sys.path.insert(0,str(TASK/'tests'))
import test_behavior

class LocalExecutor:
    # This adapter is ONLY for local semantic checks of our inspected code.
    def __init__(self,package,image='not-docker',timeout=30):
        self.package=pathlib.Path(package); self.timeout=timeout; self.records=[]
        self.image_id='LOCAL-SEMANTIC-TEST-NOT-DOCKER'; self.package_hashes={}
    def run(self,case_id,files,argv,setup=None):
        setup=setup or {};h=lambda b:hashlib.sha256(b).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            w=pathlib.Path(tmp);d=w/'data';d.mkdir();(w/'output').mkdir()
            for n,b in files.items():
                p=d/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
            a=[x.replace('/workspace',tmp) for x in argv]
            out=pathlib.Path(a[max(i for i,x in enumerate(a) if x=='--output')+1]);before=setup.get('sentinel')
            if setup.get('alias'):before=files[setup.get('alias_target','runs.json')]
            if setup.get('alias') in ('symlink','hardlink'):
                out.parent.mkdir(parents=True,exist_ok=True);target=d/setup.get('alias_target','runs.json')
                if setup['alias']=='symlink':out.symlink_to(target)
                else:os.link(target,out)
            elif before is not None and not setup.get('alias'):
                out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(before)
            r=subprocess.run([sys.executable,'-B','-m','evalguard','compare',*a],cwd=self.package.parent,capture_output=True,timeout=5)
            raw=out.read_bytes() if out.is_file() else None
            receipt=dict(case_id=case_id,exit_code=r.returncode,stderr=r.stderr.decode(errors='replace'),
                         report_bytes=raw,output_before=before,output_after=raw,
                         input_before={n:h(b) for n,b in files.items()},
                         input_after={n:h((d/n).read_bytes()) for n in files if (d/n).is_file()})
            self.records.append(receipt);return receipt

def main():
    results={}
    assert DEFAULT_CASE_TIMEOUT_SECONDS==30
    results['timeout_default']=True
    expected=['a','b']; passed=[{'case_id':'a','passed':True},{'case_id':'b','passed':True}]
    executions=[{'case_id':'a'},{'case_id':'b'}]
    checks={
        'full_success':summarize_cases(expected,passed,executions,'full'),
        'full_incomplete':summarize_cases(expected,passed[:1],executions[:1],'full'),
        'staged_incomplete':summarize_cases(expected,passed[:1],executions[:1],'staged'),
        'staged_failure':summarize_cases(expected,[{'case_id':'a','passed':False}],executions[:1],'staged'),
        'diagnostic_success':summarize_cases(expected,passed,executions,'diagnostic'),
        'duplicate_execution':summarize_cases(expected,passed,[executions[0],executions[0]],'full'),
        'bad_execution_accepted':summarize_cases(expected,passed,[{'case_id':'a','execution_error':'oom'},executions[1]],'full'),
        'infra_failure':summarize_cases(expected,[{'case_id':'a','passed':False,'infrastructure_error':'docker'},passed[1]],executions,'full')}
    statuses={'full_success':('success',1,True),'full_incomplete':('invalid',None,False),
        'staged_incomplete':('unresolved',None,False),'staged_failure':('failure',0,True),
        'diagnostic_success':('diagnostic',None,False),'duplicate_execution':('invalid',None,False),
        'bad_execution_accepted':('invalid',None,False),'infra_failure':('invalid',None,False)}
    for k,v in checks.items():
        assert (v['status'],v['benchmark_reward'],v['authoritative'])==statuses[k],(k,v)
    results['scope_and_reward_checks']={k:v['status'] for k,v in checks.items()}
    controls=dict(user='1000:1000',image='test',mounts=[],network_mode='none',memory=536870912,
                  memory_swap=536870912,nano_cpus=1000000000,pids_limit=64,privileged=False,
                  cap_drop=['ALL'],security_opt=['no-new-privileges'])
    assert not control_errors(controls,'test')
    for k,v in [('user','0:0'),('mounts',[{}]),('network_mode','bridge'),('privileged',True),('cap_drop',[]),('memory_swap',0),('image','wrong')]:
        assert k in control_errors(dict(controls,**{k:v}),'test'),k
    assert abnormal_exit({'OOMKilled':True,'ExitCode':137})
    assert signal_style_exit({'ExitCode':137}) and not abnormal_exit({'ExitCode':137,'OOMKilled':False})
    assert known_missing_path(b'Could not find the file /workspace/output/report.json in container abc','/workspace/output/report.json')
    assert not known_missing_path(b'Cannot connect to Docker daemon','/workspace/output/report.json')
    from execution_policy import timeout_attributable
    assert timeout_attributable({'StartedAt':'2026-01-01T00:00:00Z','FinishedAt':'2026-01-01T00:00:30Z'},30)
    assert not timeout_attributable({'StartedAt':'2026-01-01T00:00:10Z','FinishedAt':'2026-01-01T00:00:30Z'},30)
    from calibration_protocol import pass_metrics
    assert abs(pass_metrics(5,1)['pass_at_3']-.6)<1e-12
    assert pass_metrics(2,1)['pass_at_3'] is None
    assert pass_metrics(0,0)['pass_at_1'] is None
    results['execution_policy_checks']=True
    results['calibration_metric_checks']=True
    ids=test_behavior.case_ids(); inventory=json.loads((TASK/'tests/case_inventory.json').read_text())['case_ids']
    assert ids==inventory and len(ids)==469 and len(set(ids))==469
    assert test_behavior.case_ids('V11-jsonl-escaped')==['V11-jsonl-unicode','V11-jsonl-escaped']
    results['inventory_count']=len(ids);results['diagnostic_dependency_closure']=True
    with tempfile.TemporaryDirectory() as tmp,patch.object(trusted_grade,'DockerExecutor',LocalExecutor):
        tmp=pathlib.Path(tmp)
        diag=trusted_grade.grade(TASK/'solution/reference/evalguard',tmp/'unicode',case_filter='V11-jsonl-escaped',workers=2)
        assert diag['passed_count']==2 and diag['diagnostic_reward']==1 and not diag['authoritative']
        assert (tmp/'unicode/reward.txt').read_text().strip()=='0'
        assert (tmp/'unicode/diagnostic_reward.txt').read_text().strip()=='1'
        assert diag['effective_timeout_seconds']==30
        results['unicode_regressions']={c['case_id']:c['passed'] for c in diag['cases']}
        try:trusted_grade.grade(TASK/'solution/reference/evalguard',tmp/'unicode',case_filter='V11')
        except FileExistsError:results['historical_evidence_protection']=True
        else:raise AssertionError('prior result overwritten')
        stage=trusted_grade.grade(TASK/'environment/starter/evalguard',tmp/'baseline',mode='staged',workers=2,batch_size=4)
        assert stage['status']=='failure' and stage['benchmark_reward']==0 and stage['case_count']==4
        assert len(stage['unexecuted_case_ids'])==465 and not stage['full_suite_completed']
        results['local_staged_baseline']={k:stage[k] for k in ('status','case_count','expected_case_count','benchmark_reward','passed_count')}
    print(json.dumps(results,sort_keys=True,indent=2))
    return 0
if __name__=='__main__':raise SystemExit(main())
