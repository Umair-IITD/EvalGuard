"""Authoritative host grading; filtered diagnostics cannot establish task success."""
import argparse
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path
from candidate_executor import DockerExecutor
from execution_policy import (DEFAULT_CASE_TIMEOUT_SECONDS, DEFAULT_WORKERS,
                              DEFAULT_STAGE_BATCH, require_timeout, summarize_cases)

ROOT=Path(__file__).resolve().parents[1]
TRUSTED_TEST=ROOT/'tasks/eval-comparability-repair/tests/test_behavior.py'
CORE_RUNNER_FILES=('candidate_executor.py','container_case.py','execution_policy.py','trusted_grade.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current_verifier_hashes(tests=TRUSTED_TEST):
    return {p.relative_to(tests.parent).as_posix():digest(p)
            for p in sorted(tests.parent.rglob('*')) if p.is_file()
            and '__pycache__' not in p.parts and p.suffix in ('.py','.json','.jsonl','.sh','.md')}


def current_runner_hashes():
    return {name:digest(ROOT/'scripts'/name) for name in CORE_RUNNER_FILES}


def grade(package, evidence, tests=None, image='evalguard-phase2:local',
          timeout=DEFAULT_CASE_TIMEOUT_SECONDS, case_filter=None, *, mode='full',
          workers=DEFAULT_WORKERS, batch_size=DEFAULT_STAGE_BATCH):
    evidence=Path(evidence)
    evidence.mkdir(parents=True,exist_ok=True)
    reward=evidence/'reward.txt'; results=evidence/'results.json'
    diagnostic=evidence/'diagnostic_reward.txt'
    if any(p.exists() for p in (reward,results,diagnostic)):
        raise FileExistsError('refusing to overwrite prior grading evidence: '+str(evidence))
    reward.write_text('0\n',encoding='utf-8')
    start=time.monotonic()
    tests=Path(tests).resolve() if tests else TRUSTED_TEST
    scope='diagnostic' if case_filter is not None or tests!=TRUSTED_TEST else mode
    receipt=dict(authoritative_path='trusted host / disposable Docker candidate',
                 suite_scope=scope,case_filter=case_filter,effective_timeout_seconds=timeout,
                 workers=workers,batch_size=batch_size,cases=[],executions=[],infrastructure_errors=[])
    executor=None; expected=[]; errors=[]
    try:
        require_timeout(timeout)
        if mode not in ('full','staged') or (scope=='diagnostic' and mode=='staged'):
            raise ValueError('invalid combination of grading mode and filter/custom tests')
        if not 1<=workers<=4 or batch_size<1:
            raise ValueError('invalid grading concurrency')
        executor=DockerExecutor(package,image,timeout)
        receipt.update(image_id=executor.image_id,package_hashes=executor.package_hashes,
                       verifier_hashes=current_verifier_hashes(tests),
                       runner_hashes=current_runner_hashes())
        sys.path.insert(0,str(tests.parent))
        try:
            spec=importlib.util.spec_from_file_location('trusted_behavior',tests)
            module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
            if tests==TRUSTED_TEST:
                inventory_path=tests.parent/'case_inventory.json'
                frozen=json.loads(inventory_path.read_text(encoding='utf-8'))['case_ids']
                receipt['inventory_sha256']=digest(inventory_path)
                if module.case_ids()!=frozen:
                    raise RuntimeError('verifier inventory differs from frozen case identities')
                expected=module.case_ids(case_filter)
                receipt['cases']=module.run_suite(executor,case_filter=case_filter,mode=mode,
                                                  max_workers=workers,batch_size=batch_size)
            else:
                # Explicit custom test modules are diagnostics, never authoritative.
                if not hasattr(module,'case_ids'):
                    raise ValueError('custom diagnostic must declare case_ids')
                expected=module.case_ids(case_filter)
                receipt['cases']=module.run_suite(executor,case_filter=case_filter)
        finally:
            sys.path.pop(0)
        if not isinstance(receipt['cases'],list):
            receipt['cases']=[]; raise RuntimeError('verifier returned non-list result')
    except Exception as exc:
        errors.append(type(exc).__name__+': '+str(exc))
    if executor is not None:
        receipt['executions']=executor.records
    receipt.update(summarize_cases(expected,receipt['cases'],receipt['executions'],scope,errors))
    receipt['elapsed_seconds']=round(time.monotonic()-start,3)
    receipt['case_count']=len(receipt['cases'])
    receipt['passed_count']=sum(c.get('passed') is True for c in receipt['cases'])
    payload=json.dumps(receipt,sort_keys=True,indent=2,ensure_ascii=True,
          default=lambda b:{'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b),
          'utf8':b.decode('utf-8',errors='replace')} if isinstance(b,bytes) else str(b))
    temporary=results.with_suffix('.tmp');temporary.write_text(payload,encoding='utf-8');temporary.replace(results)
    # Diagnostic score is retained for author helpers, but reward.txt never becomes 1.
    if scope=='diagnostic':
        diagnostic.write_text(str(receipt['diagnostic_reward'])+'\n',encoding='utf-8')
    if receipt['authoritative']:
        reward.write_text(str(receipt['benchmark_reward'])+'\n',encoding='utf-8')
    print(json.dumps({k:receipt[k] for k in ('status','suite_scope','authoritative','benchmark_reward','reward',
                  'case_count','passed_count','expected_case_count','elapsed_seconds','infrastructure_errors')}))
    return receipt


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--package',type=Path,required=True)
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--tests',type=Path)
    parser.add_argument('--image',default='evalguard-phase2:local')
    parser.add_argument('--timeout',type=float,default=DEFAULT_CASE_TIMEOUT_SECONDS,
                        help='per-case timeout (default: %(default)s seconds)')
    parser.add_argument('--case-filter',action='append')
    parser.add_argument('--mode',choices=('full','staged'),default='full')
    parser.add_argument('--workers',type=int,default=DEFAULT_WORKERS)
    parser.add_argument('--batch-size',type=int,default=DEFAULT_STAGE_BATCH)
    args=parser.parse_args()
    receipt=grade(args.package,args.evidence,args.tests,args.image,args.timeout,args.case_filter,
                  mode=args.mode,workers=args.workers,batch_size=args.batch_size)
    return 2 if receipt['status'] in ('invalid','unresolved') else 0


if __name__=='__main__':
    raise SystemExit(main())
