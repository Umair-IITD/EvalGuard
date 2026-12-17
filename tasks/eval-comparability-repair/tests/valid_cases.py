"""Manual and unseen cases: expected eligible outcomes are fixed before rows exist."""
import copy
import random
import json
from pathlib import Path
from fixture_factory import fixture, row, expected, permuted


def valid_cases():
    cases = []
    public=Path(__file__).resolve().parent/'fixtures'/'public'
    public_files={p.relative_to(public).as_posix():p.read_bytes()
                  for p in public.rglob('*') if p.is_file() and not p.name.endswith('-expected.json')}
    for name,golden,b,c in [('V01-public','main-expected.json','run-001','run-002'),
                           ('V02-public','clean-expected.json','clean-001','clean-002')]:
        cases.append(dict(case_id=name,files=public_files,
                          expected=json.loads((public/golden).read_text(encoding='utf-8')),
                          baseline=b,candidate=c,n=10,x=.5,omit_threshold_flags=True,
                          requirements=(['R03','R04','R05','R06','R09','R10','R11','R12','R13','R16','R17']
                                        if name.startswith('V01') else ['R09','R10','R11','R13','R16','R17'])))
    def add(name, data, truth, n=10, x=.5, **extra):
        reqs={'V01':[3,4,5,6,9,10,11,12], 'V02':[9,10,11,13,16],
              'V03':[3,5,9,10,11,12,13], 'V04':[3,4,5,15], 'V05':[3,4,5],
              'V06':[8,9,10,11,12], 'V07':[6,7], 'V08':[9,10,12,14],
              'V09':[10,13], 'V10':[2,9,10,11,12]}
        req=['R%02d'%i for i in reqs.get(name[:3],[3,4,5,6,7,8,9,10,11,12,13,15,18])]
        if name.startswith('G'):
            req=['R%02d'%i for i in [3,4,5,6,9,10,11,12,18]]
            if name.startswith('G071'): req+=['R08']
            if any(s in name for s in ['permuted','repeat','later','metadata']): req+=['R15']
            if 'metadata' in name: req+=['R07']
            if 'threshold' in name: req+=['R13']
        req += ['R16','R17']
        report=expected(truth,n,x)
        if name.startswith('G'):
            seed=name[1:4]; b='novel-base-'+seed; c='novel-candidate-'+seed
            data=copy.deepcopy(data)
            for r in data['runs.json']['runs']: r['run_id']={'left':b,'right':c}[r['run_id']]
            for r in data['results.jsonl']: r['run_id']={'left':b,'right':c}[r['run_id']]
            report['baseline']['run_id']=b; report['candidate']['run_id']=c
            extra.update(baseline=b,candidate=c)
        cases.append(dict(case_id=name,data=data,expected=report,requirements=sorted(set(req)),n=n,x=x,**extra))
    main = [('q001', 'paired', 1, 1), ('q002', 'content_mismatch', 0, 1),
            ('q003', 'paired', 0, 1), ('q004', 'paired', 1, 0),
            ('q005', 'missing_valid_result', None, 1),
            ('q006', 'missing_valid_result', None, 1),
            ('q007', 'absent_from_candidate', 1, None),
            ('q008', 'absent_from_baseline', None, 0)]
    d, t = fixture(main, dict(zip(['duplicate_records', 'conflicting_attempts',
                                 'infrastructure_error_attempts', 'pending_attempts'], [1]*4)))
    rows = d['results.jsonl']
    rows[:] = [r for r in rows if not (r['run_id'] == 'left' and r['sample_id'] == 'q003')]
    rows += [row('left', 'q003', None, 1, 'infrastructure_error'), row('left', 'q003', 0, 2),
             row('left', 'q003', 1, 3), row('left', 'q004', 1),
             row('left', 'q005', 0), row('left', 'q005', 1),
             row('left', 'q006', None, 1, 'pending')]
    add('V01-main', d, t)
    clean = [('clean-%02d' % i, 'paired', b, c) for i, (b, c) in enumerate(
        [(1, 1)]*4 + [(0, 0)] + [(0, 1)]*3 + [(1, 0)]*2)]
    d, t = fixture(clean)
    add('V02-clean', d, t, setup={'sentinel': b'previous report\n'})
    add('V02-nested-output', d, t, output='/workspace/output/new/deep/report.json')
    labels = [('q1', 'paired', 0, 1), ('q2', 'content_mismatch', 1, 0),
              ('q3', 'paired', 1, 0), ('q4', 'paired', 1, 1),
              ('q5', 'missing_valid_result', None, 1)]
    d, t = fixture(labels, dict(conflicting_attempts=1, infrastructure_error_attempts=1, pending_attempts=1))
    d['results.jsonl'] = [r for r in d['results.jsonl'] if not
                            (r['run_id']=='left' and r['sample_id'] in ['q1', 'q4'])]
    d['results.jsonl'] += [row('left','q1',None,1,'infrastructure_error'), row('left','q1',0,2),
                         row('left','q1',1,3), row('left','q3',1,2), row('left','q4',0),
                         row('left','q4',1), row('left','q4',1,2), row('left','q5',None,1,'pending')]
    add('V03-manual-default', d, t)
    add('V03-manual-equality', d, t, 3, .6)
    d, t = fixture([('solo', 'paired', 0, 1)], dict(duplicate_records=2, conflicting_attempts=1))
    d['results.jsonl'] = [row('left','solo',s,1, note=str(i)) for i,s in enumerate([0,0,1,1])]
    d['results.jsonl'] += [row('left','solo',None,1,'pending'),row('left','solo',0,3),
                         row('left','solo',1,7),row('right','solo',1)]
    add('V04-conflict-duplicates', d, t)
    add('V04-permutation', permuted(d), t, equal_bytes='V04-conflict-duplicates')
    d, t = fixture([('gap', 'paired', 0, 0)], dict(duplicate_records=2,
                      infrastructure_error_attempts=1, pending_attempts=1))
    d['results.jsonl'] = [row('left','gap',None,2,'infrastructure_error')]*2
    d['results.jsonl'] += [row('left','gap',None,4,'pending')]*2
    d['results.jsonl'] += [row('left','gap',0,9),row('left','gap',1,20),row('right','gap',0,4)]
    d['runs.json']['runs'].append(dict(d['runs.json']['runs'][0],run_id='unselected-gap'))
    d['results.jsonl'] += [row('unselected-gap','gap',0),row('unselected-gap','gap',1),
                         row('unselected-gap','gap',1)]
    add('V05-gaps-repeated-incomplete', d, t)
    labels = [('a','absent_from_candidate',0,None),('b','content_mismatch',None,None),
              ('c','policy_mismatch',None,1),('d','policy_mismatch',0,1),
              ('e','policy_mismatch',1,0),('f','absent_from_baseline',None,1)]
    d, t = fixture(labels, policy=True)
    add('V06-policy-version-precedence',d,t)
    d2 = copy.deepcopy(d)
    d2['runs.json']['runs'][1].update(policy_id='other',policy_version='1')
    add('V06-policy-id-precedence',d2,t)
    labels = [(sid, 'missing_valid_result' if sid=='c' else 'paired' if sid in ['d','e'] else k,b,c)
              for sid,k,b,c in labels]
    d,t = fixture(labels)
    add('V06-matching-policy',d,t)
    labels = [('content-%d'%i,'content_mismatch' if i<6 else 'paired',1,0) for i in range(7)]
    d,t=fixture(labels)
    a=d['datasets/z.json']['samples']; b=d['datasets/a.json']['samples']
    for i in range(7):
        b[i]=copy.deepcopy(a[i])
    b[0]['prompt'] += ' '
    b[1]['reference_answer'] = 'different'
    b[2]['context'] = {'nested': {'changed': True}}
    a[3]['reference_answer']=[1,2]; b[3]['reference_answer']=[2,1]
    a[4]['reference_answer']=1; b[4]['reference_answer']=1.0
    a[5]['reference_answer']=True; b[5]['reference_answer']=1
    for sample in [a[6],b[6]]:
        sample.update(prompt='Unicode café 雪',context={'z':1,'a':{'x':2}}, extra='ignored')
    b[6]['metadata']={'different':True}; b[6]['context']={'a':{'x':2},'z':1}
    add('V07-canonical-content',d,t)
    for name, labels in [('empty',[]),('left-empty',[('only','absent_from_baseline',None,0)]),
                         ('right-empty',[('only','absent_from_candidate',1,None)]),
                         ('missing',[('m','missing_valid_result',None,None)]),
                         ('disjoint',[('a','absent_from_baseline',None,1),('b','absent_from_candidate',0,None)]),
                         ('zero-score',[('zero','paired',0,0)])]:
        d,t=fixture(labels); add('V08-'+name,d,t,0,0)
    labels=[('t%d'%i,'paired' if i<3 else 'missing_valid_result',i%2 if i<3 else None,
             1 if i<3 else None) for i in range(5)]
    d,t=fixture(labels)
    for n in [2,3,4]:
        for x in [.59,.6,.61]:
            add('V09-edge-%s-%s'%(n,x),d,t,n,x)
    d,t=fixture([('u%d'%i,'paired' if i<3 else 'absent_from_baseline',i%2 if i<3 else None,1) for i in range(5)])
    add('V09-unequal',d,t,3,.6)
    d,t=fixture([('p%d'%i,'paired' if i==0 else 'missing_valid_result',0 if i==0 else None,1 if i==0 else None) for i in range(3)])
    for x in [.333333331,.333333334]: add('V09-precision-'+str(x),d,t,1,x)
    d,t=fixture([('s1','paired',0,1),('s2','paired',0,1),('s3','paired',1,0),
                 ('old','absent_from_candidate',1,None),('new','absent_from_baseline',None,0)])
    add('V10-direction',d,t)
    swap=dict(case_id='V10-swapped',data=d,expected=expected(t,swap=True),n=10,x=.5,
              requirements=['R02','R10','R11','R12'],swap=True)
    cases.append(swap)
    isolated=copy.deepcopy(d)
    isolated['runs.json']['runs'].append(dict(isolated['runs.json']['runs'][0],run_id='unselected'))
    isolated['results.jsonl'] += [row('unselected','s1',0),row('unselected','s1',1),row('unselected','s1',1)]
    add('V10-unselected',isolated,t,equal_bytes='V10-direction')
    for seed in [19,71,203]:
        rng=random.Random(seed); labels=[]
        for i in range(12+seed%19):
            kind=['paired','paired','paired','missing_valid_result','content_mismatch',
                  'absent_from_baseline','absent_from_candidate'][i%7]
            b,c=rng.randrange(2),rng.randrange(2)
            if kind in ['missing_valid_result','absent_from_baseline']: b=None
            if kind=='absent_from_candidate': c=None
            if seed==71 and kind=='paired': kind='policy_mismatch'
            labels.append(('novel-%s-%02d'%(seed,i),kind,b,c))
        d,t=fixture(labels,dict(duplicate_records=1,conflicting_attempts=1,
                              infrastructure_error_attempts=1,pending_attempts=1),policy=seed==71,
                    family='seed-family-%s'%seed)
        sid=labels[0][0]; b=labels[0][2]
        d['results.jsonl'] += [row('left',sid,b),row('left',sid,1-b,99),
                              row('left',sid,0,88),row('left',sid,1,88),
                              row('left',sid,None,44,'pending'),row('left',sid,None,55,'infrastructure_error')]
        # Policy incompatibility applies to every otherwise unchanged shared sample.
        if seed==71:
            t['labels']=[(s,'policy_mismatch' if k=='missing_valid_result' else k,b,c) for s,k,b,c in t['labels']]
        rng.shuffle(d['results.jsonl'])
        name='G%03d'%seed
        add(name,d,t,2,.1)
        add(name+'-permuted',permuted(d,seed),t,2,.1,equal_bytes=name)
        add(name+'-repeat',d,t,2,.1,equal_bytes=name)
        if seed!=71:
            mutated=copy.deepcopy(d); mt=copy.deepcopy(t)
            mutated['results.jsonl'].append(copy.deepcopy(d['results.jsonl'][0]))
            mt['diagnostics']['duplicate_records']+=1
            add(name+'-delivery',mutated,mt,2,.1)
            mutated=copy.deepcopy(d)
            mutated['results.jsonl'].append(row('left',sid,1-b,200))
            add(name+'-later',mutated,t,2,.1,equal_bytes=name)
            mutated=copy.deepcopy(d)
            for path in ['datasets/z.json','datasets/a.json']:
                for s in mutated[path]['samples']: s['metadata']={'seed':seed}
            add(name+'-metadata',mutated,t,2,.1,equal_bytes=name)
            mutated=copy.deepcopy(d); mt=copy.deepcopy(t)
            next(s for s in mutated['datasets/a.json']['samples'] if s['sample_id']==sid)['reference_answer']='changed'
            mt['labels']=[(s,'content_mismatch' if s==sid else k,b,c) for s,k,b,c in mt['labels']]
            add(name+'-answer',mutated,mt,2,.1)
            add(name+'-threshold',d,t,999,1)
    # JSONL is LF-delimited. U+2028/U+2029/U+0085 inside JSON strings are legal.
    from fixture_factory import render
    d,t=fixture([('line\u2028separator','paired',0,1),
                 ('paragraph\u2029separator','paired',1,0),
                 ('next\u0085line','paired',1,1)])
    d['results.jsonl'][0]['ignored']='literal\u2028\u2029\u0085'
    add('V11-jsonl-unicode',d,t,1,.5)
    cases[-1]['requirements']=['R01','R06','R10','R16','R17','R18']
    escaped=render(d)
    escaped['results.jsonl']=b'\n'.join(json.dumps(r,ensure_ascii=True).encode('utf-8') for r in d['results.jsonl'])+b'\n'
    add('V11-jsonl-escaped',d,t,1,.5,files=escaped,equal_bytes='V11-jsonl-unicode')
    cases[-1]['requirements']=['R01','R06','R10','R15','R16','R17','R18']
    return cases
