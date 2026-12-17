"""Trusted final-freeze gate and conservative per-model statistics. No provider calls."""
import argparse
import hashlib
import json
import math
import re
import tempfile
from pathlib import Path
from container_case import package_files
from evidence_paths import evidence_key, serialized_path, evidence_links
from execution_policy import control_errors, summarize_cases, DEFAULT_CASE_TIMEOUT_SECONDS
from export_solver_bundle import export
from trusted_grade import ROOT, TRUSTED_TEST, current_runner_hashes, current_verifier_hashes, digest

TASK=ROOT/'tasks/eval-comparability-repair'
INVENTORY=TRUSTED_TEST.parent/'case_inventory.json'
REQUIRED_PREFLIGHT=('docker_controls','known_absence_vs_copy_failure','oom_and_deadline_classification',
                    'diagnostic_scope','staged_equivalence','artifact_and_reward_isolation',
                    'disk_policy','public_export','solver_transport','solver_isolation')


def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def fingerprint(obj):return hashlib.sha256(canonical(obj)).hexdigest()
def hashes(path):return {n:hashlib.sha256(b).hexdigest() for n,b in sorted(package_files(path).items())}
def solution_hashes():
    root=TASK/'solution'
    paths=[root/'solve.sh',*(root/'reference/evalguard').rglob('*')]
    return {'solution/'+p.relative_to(root).as_posix():digest(p) for p in paths
            if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}


def distinct_receipts(paths):
    paths=[trusted_path(p) for p in paths]
    insist(len(set(paths))==len(paths) and len({digest(p) for p in paths})==len(paths),
           'duplicate receipt path or content')
    return paths


def verify_frozen_public(freeze):
    insist(digest(TASK/'solution/solve.sh')==freeze['solve_script_sha256'],'solve script changed after freeze')
    with tempfile.TemporaryDirectory(prefix='evalguard-aggregate-public-') as temporary:
        current=export(Path(temporary)/'bundle')['files_sha256']
    insist(current==freeze['public_bundle_hashes'],'public export changed after freeze')
def insist(ok,message):
    if not ok:raise ValueError(message)
def trusted_path(p):
    p=Path(p);p=(ROOT/p).resolve() if not p.is_absolute() else p.resolve()
    insist(ROOT in p.parents and p.is_file(),'receipt must be a trusted file inside the author repository: '+str(p))
    return p


def current_identity(image_id):
    insist(bool(re.fullmatch(r'sha256:[0-9a-f]{64}',image_id)),'require immutable Docker image ID')
    ids=load(INVENTORY)['case_ids']
    insist(len(ids)==469 and len(set(ids))==469,'unexpected case inventory')
    return dict(image_id=image_id,inventory_sha256=digest(INVENTORY),case_ids=ids,
                verifier_hashes=current_verifier_hashes(),runner_hashes=current_runner_hashes(),
                case_timeout_seconds=DEFAULT_CASE_TIMEOUT_SECONDS)


def verify_grade(path,identity,package=None,required=None,full=False):
    p=trusted_path(path);r=load(p)
    for key in ('image_id','inventory_sha256','verifier_hashes','runner_hashes'):
        insist(r.get(key)==identity[key],'grade identity mismatch: '+key)
    insist(r.get('effective_timeout_seconds')==identity['case_timeout_seconds'],'wrong case timeout')
    insist(r.get('suite_scope') in ('full','staged') and r.get('case_filter') is None,'diagnostic receipt cannot establish benchmark reward')
    if full:insist(r.get('full_suite_completed') is True,'complete full case coverage required')
    insist(r.get('workers')==4 and r.get('batch_size')==8,'use frozen workers=4 and batch_size=8')
    s=summarize_cases(identity['case_ids'],r['cases'],r['executions'],r['suite_scope'],r.get('infrastructure_errors',[]))
    insist(s['authoritative'] and r.get('authoritative') is True and s['status']==r.get('status')
           and s['benchmark_reward']==r.get('benchmark_reward'),'invalid/unresolved/non-authoritative receipt')
    insist(s['expected_case_count']==r.get('expected_case_count') and s['executed_case_count']==r.get('executed_case_count')
           and s['full_suite_completed']==r.get('full_suite_completed'),'case accounting mismatch')
    insist((p.parent/'reward.txt').read_text().strip()==str(s['benchmark_reward']),'reward file disagrees with receipt')
    for e in r['executions']:
        insist(not control_errors(e.get('prestart_security_controls',{}),identity['image_id']),'prestart security mismatch')
        insist(not control_errors(e.get('security_controls',{}),identity['image_id']),'poststart security mismatch')
    if package is not None:insist(r.get('package_hashes')==package,'candidate package hash mismatch')
    if required is not None:insist(s['benchmark_reward']==required,'unexpected QC reward')
    return r


def create_freeze(image_id,baseline,oracle,apply,public_bundle,preflight,out):
    out=Path(out);insist(not out.exists(),'refusing to overwrite final freeze')
    identity=current_identity(image_id)
    insist(len(baseline)==len(oracle)==len(apply)==2,'require two independent baseline/oracle/apply receipts')
    allpaths=distinct_receipts((*baseline,*oracle,*apply))
    bh=hashes(TASK/'environment/starter/evalguard');rh=hashes(TASK/'solution/reference/evalguard')
    for b in baseline:
        result=verify_grade(b,identity,bh,0)
        verdicts={c['case_id']:c['passed'] for c in result['cases']}
        insist(verdicts.get('V01-public') is False and verdicts.get('V02-public') is True,'baseline must fail main and pass clean control')
    for a,o in zip(apply,oracle):
        a=load(trusted_path(a))
        insist(a.get('solution_hashes')==solution_hashes(),'actual solve payload differs from current solution')
        insist(a.get('solve_exit')==0 and a.get('stale_package_file_removed') is True and a.get('image_id')==image_id
               and a.get('package_hashes')==rh,'actual solve.sh application receipt mismatch')
        verify_grade(o,identity,rh,1,full=True)
    # Recreate public export independently and compare exact file bytes.
    with tempfile.TemporaryDirectory(prefix='evalguard-freeze-public-') as temp:
        expected=export(Path(temp)/'bundle')['files_sha256']
    bundle=Path(public_bundle).resolve()
    insist(ROOT not in bundle.parents and bundle!=ROOT,'public bundle must be outside author repository')
    actual={p.relative_to(bundle).as_posix():digest(p) for p in bundle.rglob('*') if p.is_file() and not p.is_symlink()}
    insist(actual==expected and not any(p.is_symlink() for p in bundle.rglob('*')),'public export path/hash mismatch')
    preflight=trusted_path(preflight);checks=load(preflight)['checks'];check_hashes={}
    for name in REQUIRED_PREFLIGHT:
        row=checks.get(name,{})
        insist(row.get('passed') is True and isinstance(row.get('evidence'),list) and bool(row['evidence']),'missing runtime preflight evidence: '+name)
        check_hashes[name]=evidence_links(row['evidence'], ROOT)
    freeze=dict(identity=identity,public_bundle_hashes=expected,public_bundle_sha256=fingerprint(expected),
                starter_package_hashes=bh,reference_package_hashes=rh,solve_script_sha256=digest(TASK/'solution/solve.sh'),
                qc_receipts=evidence_links(allpaths, ROOT),
                preflight_sha256=digest(preflight),preflight_evidence=check_hashes,workers=4,batch_size=8,
                solver_budget_seconds=600,provenance='original synthetic task; controlled plain Docker path')
    freeze['freeze_id']=fingerprint(freeze)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(freeze,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    return freeze


def pass_metrics(n,c):
    insist(0<=c<=n,'invalid pass counts')
    return {'valid_attempts':n,'successes':c,'pass_at_1':c/n if n else None,
            'pass_at_3':1-math.comb(n-c,3)/math.comb(n,3) if n>=3 else None,
            'provisional':n<5}


def aggregate(freeze_path,manifest_path):
    f=load(trusted_path(freeze_path));identity=f['identity'];key=f['freeze_id']
    insist(f.get('synthetic') is not True,'synthetic freeze forbidden')
    insist(fingerprint({k:v for k,v in f.items() if k!='freeze_id'})==key,'freeze ID mismatch')
    insist(current_identity(identity['image_id'])==identity,'current core differs from frozen core')
    verify_frozen_public(f)
    insist(hashes(TASK/'environment/starter/evalguard')==f['starter_package_hashes'],'starter changed after freeze')
    insist(hashes(TASK/'solution/reference/evalguard')==f['reference_package_hashes'],'reference changed after freeze')
    m=load(trusted_path(manifest_path));insist(m.get('freeze_id')==key,'manifest version mismatch')
    seen=set();sessions=set();provider_sessions=set();grade_paths=set();grade_digests=set();groups={};excluded=[]
    for row in m['trials']:
        insist(row.get('synthetic') is not True,'synthetic trial forbidden')
        rid=row['run_id'];sid=row['session_id']
        insist(isinstance(rid,str) and bool(rid) and rid not in seen and isinstance(sid,str) and bool(sid) and sid not in sessions,'duplicate/missing trial or session identity')
        seen.add(rid);sessions.add(sid)
        group=tuple(row[k] for k in ('model_id','model_version','harness','harness_version','reasoning_effort','solver_budget_seconds'))
        g=groups.setdefault(group,{'valid':0,'successes':0,'invalid':0,'unresolved':0,'runs':[]})
        provider_id=row.get('provider_session_id')
        if provider_id:
            insist(isinstance(provider_id,str) and bool(provider_id.strip()) and provider_id not in provider_sessions,'invalid/duplicate provider session')
            provider_sessions.add(provider_id)
        status=row['status'];g['runs'].append(rid)
        if status in ('invalid','unresolved'):
            insist(bool(row.get('reason')),'excluded trial requires reason')
            g[status]+=1;excluded.append({'run_id':rid,'status':status,'reason':row['reason']});continue
        insist(status=='graded' and row.get('solver_isolation_verified') is True,'unverified or unknown solve status')
        insist(row.get('public_bundle_sha256')==f['public_bundle_sha256'] and row.get('solver_budget_seconds')==f['solver_budget_seconds'],'public bundle or solver budget mismatch')
        insist(row.get('instruction_sha256')==f['public_bundle_hashes']['instruction.md'],'instruction mismatch')
        insist(isinstance(row.get('package_hashes'),dict) and bool(row['package_hashes']),'missing collected package hashes')
        provider_id=row.get('provider_session_id')
        insist(isinstance(provider_id,str) and bool(provider_id.strip()),'missing provider session')
        grade_path=serialized_path(row['grade_receipt'],ROOT)
        insist(grade_path not in grade_paths,'same grade receipt reused by multiple trials')
        grade_digest=digest(grade_path)
        insist(grade_digest not in grade_digests,'same grade receipt content reused by multiple trials')
        grade_digests.add(grade_digest)
        grade_paths.add(grade_path)
        r=verify_grade(grade_path,identity,row['package_hashes'])
        g['valid']+=1;g['successes']+=r['benchmark_reward']
    reports=[]
    fields=('model_id','model_version','harness','harness_version','reasoning_effort','solver_budget_seconds')
    for group,g in sorted(groups.items(),key=lambda item:str(item[0])):
        reports.append(dict(zip(fields,group))|pass_metrics(g['valid'],g['successes'])|
                       {'invalid_attempts':g['invalid'],'unresolved_attempts':g['unresolved'],'run_ids':g['runs']})
    return {'freeze_id':key,'groups':reports,'excluded_trials':excluded,'total_attempts':len(seen)}


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action',required=True)
    f=sub.add_parser('freeze');f.add_argument('--image-id',required=True)
    for name in ('baseline','oracle','apply'):f.add_argument('--'+name,action='append',required=True)
    for name in ('public-bundle','preflight','out'):f.add_argument('--'+name,type=Path,required=True)
    a=sub.add_parser('aggregate');a.add_argument('--freeze',type=Path,required=True);a.add_argument('--manifest',type=Path,required=True);a.add_argument('--out',type=Path,required=True)
    x=p.parse_args()
    if x.action=='freeze': print(create_freeze(x.image_id,x.baseline,x.oracle,x.apply,x.public_bundle,x.preflight,x.out)['freeze_id'])
    else:
        insist(not x.out.exists(),'refusing to overwrite aggregate evidence')
        report=aggregate(x.freeze,x.manifest);x.out.parent.mkdir(parents=True,exist_ok=True)
        x.out.write_text(json.dumps(report,sort_keys=True,indent=2)+'\n',encoding='utf-8');print(json.dumps(report))
    return 0
if __name__=='__main__':raise SystemExit(main())
