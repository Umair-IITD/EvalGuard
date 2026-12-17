"""Trusted host assertions; candidate code is invoked only through Executor.run."""
import hashlib
import json
import math
from concurrent.futures import ThreadPoolExecutor
from fixture_factory import render
from valid_cases import valid_cases
from invalid_cases import invalid_cases


def compare(actual, wanted, path='$'):
    failures=[]
    if isinstance(wanted, dict):
        if type(actual) is not dict:
            return ['%s expected object, actual %r' % (path,actual)]
        if set(actual)!=set(wanted):
            failures.append('%s expected keys %r, actual %r'%(path,sorted(wanted),sorted(actual)))
        if list(actual)!=sorted(actual): failures.append('%s keys not sorted'%path)
        for key in wanted.keys() & actual.keys():
            failures += compare(actual[key],wanted[key],path+'.'+key)
    elif isinstance(wanted,list):
        if type(actual) is not list or actual!=wanted:
            failures.append('%s expected %r, actual %r'%(path,wanted,actual))
    elif wanted is None:
        if actual is not None: failures.append('%s expected null, actual %r'%(path,actual))
    elif type(wanted) is int:
        if type(actual) is not int or actual!=wanted:
            failures.append('%s expected integer %r, actual %r'%(path,wanted,actual))
    elif type(wanted) is float:
        mismatch = (type(actual) not in (int,float) or not math.isfinite(actual)
                    or (actual != wanted if path.endswith('.min_coverage') else abs(actual-wanted)>1e-8))
        if mismatch:
            failures.append('%s expected number %.12g, actual %r'%(path,wanted,actual))
    elif type(actual) is not type(wanted) or actual!=wanted:
        failures.append('%s expected %r, actual %r'%(path,wanted,actual))
    return failures


def parse_report(raw):
    def obj(pairs):
        out={}
        for key,value in pairs:
            if key in out: raise ValueError('duplicate report key '+key)
            out[key]=value
        return out
    def bad(value): raise ValueError('nonfinite report number '+value)
    return json.loads(raw.decode('utf-8'),object_pairs_hook=obj,parse_constant=bad)


def build_cases(case_filter=None):
    cases=[dict(c,valid=True) for c in valid_cases()]
    cases += [dict(c,valid=False) for c in invalid_cases()]
    ids=[c['case_id'] for c in cases]
    if len(ids)!=len(set(ids)):
        raise ValueError('duplicate verifier case identity')
    if case_filter is None:
        return cases
    filters=[case_filter] if isinstance(case_filter,str) else list(case_filter)
    selected={c['case_id'] for c in cases if any(c['case_id'].startswith(p) for p in filters)}
    if not selected:
        raise ValueError('empty diagnostic case selection')
    by_id={c['case_id']:c for c in cases}
    # Include byte-equivalence prerequisites even for a narrow diagnostic filter.
    pending=list(selected)
    while pending:
        prior=by_id[pending.pop()].get('equal_bytes')
        if prior and prior not in selected:
            if prior not in by_id:
                raise ValueError('unknown metamorphic prerequisite '+prior)
            selected.add(prior);pending.append(prior)
    return [c for c in cases if c['case_id'] in selected]


def case_ids(case_filter=None):
    return [c['case_id'] for c in build_cases(case_filter)]


def run_suite(executor, case_filter=None, mode='full', max_workers=4, batch_size=8):
    """Full/diagnostic executes every selected case; staged stops after a failed batch."""
    if mode not in ('full','staged') or (mode=='staged' and case_filter is not None):
        raise ValueError('invalid execution mode')
    if not 1<=max_workers<=4 or batch_size<1:
        raise ValueError('invalid execution concurrency')
    cases=build_cases(case_filter)
    def invoke(case):
        files=case['files'] if 'files' in case else render(case['data'])
        argv=['--baseline',case.get('baseline') or ('right' if case.get('swap') else 'left'),
              '--candidate',case.get('candidate') or ('left' if case.get('swap') else 'right'),
              '--data-dir','/workspace/data','--output',case.get('output') or '/workspace/output/report.json']
        if case['valid'] and not case.get('omit_threshold_flags'):
            argv += ['--min-pairs',str(case['n']),'--min-coverage',str(case['x'])]
        argv += case.get('flags',[])
        try:
            return executor.run(case['case_id'],files,argv,case.get('setup'))
        except Exception as exc:
            return dict(infrastructure_error=repr(exc))
    receipts=[]; reports={}
    # A fresh executor container per case. Stable receipt order preserves the
    # byte-equivalence relationships across batches.
    def assert_case(case,result):
        name=case['case_id']; requirements=case['requirements']; failures=[]
        files=case['files'] if 'files' in case else render(case['data'])
        infra=result.get('infrastructure_error')
        # Docker's 128+signal status alone cannot distinguish a deliberate exit
        # from a signal. Do not award an invalid-input pass on ambiguous termination.
        if not case['valid'] and result.get('signal_style_exit') and not result.get('execution_error'):
            infra=infra or 'ambiguous signal-style exit; diagnose before counting trial'
        if infra: failures.append('infrastructure_error: '+str(infra))
        if result.get('execution_error'):
            failures.append('R16 execution/artifact failure: '+str(result['execution_error']))
        before={p:hashlib.sha256(raw).hexdigest() for p,raw in files.items()}
        if result.get('input_before')!=before:
            failures.append('R17 runner input_before differs from supplied fixture hashes')
        if result.get('input_after')!=before:
            failures.append('R17 input files changed or missing: expected %r actual %r'%(before,result.get('input_after')))
        code=result.get('exit_code')
        raw=result.get('report_bytes')
        if case['valid']:
            if code!=0: failures.append('R16 valid comparison expected exit 0, actual %r; stderr %r'%(code,result.get('stderr')))
            if not isinstance(raw,bytes) or not raw:
                failures.append('R16 valid comparison missing report bytes')
            else:
                try:
                    actual=parse_report(raw)
                    failures += compare(actual,case['expected'])
                    # Algebraic identities independently constrain full-report expectations.
                    comp=actual.get('comparison',{}); exc=actual.get('exclusions',{})
                    if comp.get('union_samples')!=comp.get('paired_samples',0)+sum(exc.values()):
                        failures.append('R12 union accounting broken')
                    if comp.get('paired_samples')!=sum(comp.get('transitions',{}).values()):
                        failures.append('R11 transition accounting broken')
                except Exception as exc:
                    failures.append('R16 report parse/schema failure '+repr(exc))
                prior=case.get('equal_bytes')
                if prior and prior not in reports:
                    failures.append('R15 missing prerequisite report '+prior)
                elif prior and reports[prior]!=raw:
                    failures.append('R15 equivalent fixture bytes differ from '+prior)
                reports[name]=raw
        else:
            if type(code) is not int or code==0:
                failures.append('R01 invalid input expected nonzero exit, actual %r'%code)
            if not str(result.get('stderr') or '').strip():
                failures.append('R01 invalid input expected useful nonempty stderr')
            if result.get('output_before')!=result.get('output_after'):
                failures.append('R17 invalid comparison changed output bytes')
            if not case.get('setup') and result.get('output_after') is not None:
                failures.append('R17 invalid comparison created output')
        receipt=dict(case_id=name,requirements=requirements,passed=not failures,
                     failures=['%s [%s] %s'%(name,','.join(requirements),f) for f in failures])
        if infra: receipt['infrastructure_error']=infra
        return receipt
    # In staged mode a batch ends only after all of its launched cases finish.
    # Unexecuted later cases are not reported as failures or passes.
    step=batch_size if mode=='staged' else len(cases)
    if not step:
        raise ValueError('empty verifier suite')
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for offset in range(0,len(cases),step):
            batch=cases[offset:offset+step]
            results=list(pool.map(invoke,batch))
            group=[assert_case(c,r) for c,r in zip(batch,results)]
            receipts.extend(group)
            if mode=='staged' and any(not c['passed'] for c in group):
                break
    return receipts
