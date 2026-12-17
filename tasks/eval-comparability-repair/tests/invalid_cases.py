"""Each invalid mutation starts from a fresh known-valid small fixture."""
import copy
from fixture_factory import fixture, render, enc, row


def invalid_cases():
    base, _ = fixture([('x','paired',0,1)])
    cases=[]
    def add(name, mutate=None, files=None, flags=None, setup=None, output=None):
        d=copy.deepcopy(base)
        if mutate: mutate(d)
        data=render(d) if files is None else files
        cases.append(dict(case_id='I-'+name, files=data, flags=flags or [],
                          setup=setup, output=output,
                          requirements=['R01','R16','R17']))
    def replace(path,value): return lambda d: d.__setitem__(path,value)
    def field(path, target, key, value, remove=False):
        def mutation(d):
            obj=d[path]
            for part in target: obj=obj[part]
            if remove: obj.pop(key)
            else: obj[key]=value
        return mutation
    paths=['datasets/z.json','policies.json','runs.json','results.jsonl']
    for path in paths:
        for label,raw in [('syntax',b'{broken'),('duplicate-key',b'{"a":1,"a":2}'),
                          ('nested-duplicate',b'{"outer":{"x":1,"x":2}}'),
                          ('nan',b'{"x":NaN}'),('infinity',b'{"x":Infinity}'),
                          ('overflow',b'{"x":1e999}')]:
            files=render(base); files[path]=raw
            add(path.replace('/','-')+'-'+label,files=files)
        files=render(base); files.pop(path)
        add('missing-'+path.replace('/','-'),files=files)
    # Embedded duplicate/nonfinite keys in otherwise valid structures ensure strict loading.
    for path in paths:
        for label,extra in [('duplicate',b'"ignored":1,"ignored":2'),
                            ('nan',b'"ignored":NaN'),('infinity',b'"ignored":Infinity'),
                            ('overflow',b'"ignored":1e999')]:
            files=render(base)
            # Insert extras in a fully valid top-level object or first result object.
            raw=files[path]
            index=raw.index(b'{')+1
            files[path]=raw[:index]+extra+b','+raw[index:]
            add('strict-valid-shape-'+path.replace('/','-')+'-'+label,files=files)
    for label,needle,replacement in [('nested-context-duplicate',b'"context": {}',b'"context":{"x":1,"x":2}'),
                                     ('nested-context-nan',b'"context": {}',b'"context":{"x":NaN}'),
                                     ('nested-answer-overflow',b'"reference_answer": {"answer": "x"}',b'"reference_answer":1e999')]:
        files=render(base); files['datasets/z.json']=files['datasets/z.json'].replace(needle,replacement)
        add(label,files=files)
    for path in paths:
        for label,value in [('array',[]),('null',None),('string','wrong'),('number',7)]:
            # Results is a sequence of objects; each wrong line independently invalid.
            add('root-'+path.replace('/','-')+'-'+label,
                replace(path,[value] if path=='results.jsonl' else value))
    specs=[('manifest','datasets/z.json',[],['dataset_id','version','samples']),
           ('sample','datasets/z.json',['samples',0],['sample_id','prompt','reference_answer','context','metadata']),
           ('policy','policies.json',['policies',0],['policy_id','version']),
           ('run','runs.json',['runs',0],['run_id','model_id','dataset_id','dataset_version','policy_id','policy_version']),
           ('result','results.jsonl',[0],['run_id','sample_id','attempt','status','score'])]
    for label,path,target,keys in specs:
        for key in keys:
            add('missing-%s-%s'%(label,key),field(path,target,key,None,True))
    for label,path,target,keys in specs:
        for key in keys:
            if key in ['reference_answer','score','attempt','samples','context','metadata','prompt','status']: continue
            for valname,val in [('empty',''),('bool',True),('number',1),('null',None)]:
                add('type-%s-%s-%s'%(label,key,valname),field(path,target,key,val))
    for label,path,target,key in [('samples','datasets/z.json',[],'samples'),
                                 ('policies','policies.json',[],'policies'),
                                 ('runs','runs.json',[],'runs')]:
        for name,value in [('object',{}),('null',None),('string','x')]:
            add('list-'+label+'-'+name,field(path,target,key,value))
        for name,value in [('null',None),('list',[]),('string','x')]:
            add('entry-'+label+'-'+name,field(path,target,key,[value]))
    for key in ['context','metadata']:
        for name,value in [('list',[]),('null',None),('string','x')]:
            add('sample-'+key+'-'+name,field('datasets/z.json',['samples',0],key,value))
    add('prompt-number',field('datasets/z.json',['samples',0],'prompt',4))
    def duplicate_manifest(d): d['datasets/duplicate.json']=copy.deepcopy(d['datasets/z.json'])
    add('duplicate-manifest',duplicate_manifest)
    for label,path,key in [('sample','datasets/z.json','samples'),('policy','policies.json','policies'),('run','runs.json','runs')]:
        def dup(d,path=path,key=key): d[path][key].append(copy.deepcopy(d[path][key][0]))
        add('duplicate-'+label,dup)
    for key in ['dataset_id','dataset_version','policy_id','policy_version']:
        add('unknown-'+key,field('runs.json',['runs',0],key,'unknown'))
    for key in ['run_id','sample_id']:
        add('unknown-result-'+key,field('results.jsonl',[0],key,'unknown'))
    def unselected_bad(d):
        d['runs.json']['runs'].append(dict(d['runs.json']['runs'][0],run_id='unselected'))
        d['results.jsonl'].append(row('unselected','missing-sample',1))
    add('unknown-unselected-sample',unselected_bad)
    def unselected_run_bad(d):
        d['runs.json']['runs'].append(dict(d['runs.json']['runs'][0],run_id='unselected',dataset_id='unknown'))
    add('unknown-unselected-dataset',unselected_run_bad)
    for name,value in [('bool',True),('float',1.0),('zero',0),('negative',-1),('null',None),('string','1')]:
        add('attempt-'+name,field('results.jsonl',[0],'attempt',value))
    for name,value in [('bool',True),('float',1.0),('two',2),('negative',-1),('null',None),('string','0')]:
        add('score-'+name,field('results.jsonl',[0],'score',value))
    for status in ['pending','infrastructure_error']:
        add('incomplete-score-'+status,field('results.jsonl',[0],'status',status))
    for name,value in [('unknown','complete'),('empty',''),('bool',True),('null',None)]:
        add('status-'+name,field('results.jsonl',[0],'status',value))
    add('unknown-selected',flags=['--baseline','not-registered'])
    add('same-run',flags=['--candidate','left'])
    def family(d):
        d['datasets/a.json']['dataset_id']='different'
        d['runs.json']['runs'][1]['dataset_id']='different'
    add('different-family',family)
    for value in ['-1','1.5','nan','inf','abc']:
        add('min-pairs-'+value,flags=['--min-pairs',value])
    for value in ['-0.1','1.1','nan','inf','-inf','abc']:
        add('min-coverage-'+value,flags=['--min-coverage',value])
    for alias in ['direct','symlink','hardlink']:
        add('output-alias-'+alias,setup=dict(alias=alias,alias_target='runs.json'),
            output='/workspace/data/runs.json' if alias=='direct' else '/workspace/output/report.json')
    # Every invalid logical subcase is exercised with absent output and with sentinel,
    # except aliases, whose preserved original input is the preexisting output.
    doubled=[]
    for c in cases:
        if c.get('setup'):
            doubled.append(c)
        else:
            doubled.append(dict(c,case_id=c['case_id']+'-absent'))
            doubled.append(dict(c,case_id=c['case_id']+'-sentinel',setup={'sentinel':b'KEEP INVALID OUTPUT\n'}))
    return doubled
