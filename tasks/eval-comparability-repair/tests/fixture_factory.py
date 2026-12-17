"""Trusted synthetic fixtures. Goldens aggregate declared labels, never application code."""
import copy
import json
import random

EXCLUSIONS = ['absent_from_baseline', 'absent_from_candidate', 'content_mismatch',
              'policy_mismatch', 'missing_valid_result']
DIAGNOSTICS = ['duplicate_records', 'conflicting_attempts',
               'infrastructure_error_attempts', 'pending_attempts']


def enc(value):
    return json.dumps(value, ensure_ascii=False).encode('utf-8')


def row(run, sample, score, attempt=1, status='completed', **extra):
    return dict(run_id=run, sample_id=sample, attempt=attempt, status=status,
                score=score, **extra)


def fixture(labels, diagnostics=None, policy=False, family='hidden-family'):
    """labels: (id, exclusion-or-paired, baseline eligible score, candidate score)."""
    manifests = []
    records = []
    for side, run in [('baseline', 'left'), ('candidate', 'right')]:
        samples = []
        for sid, kind, b, c in labels:
            if kind == ('absent_from_baseline' if side == 'baseline' else 'absent_from_candidate'):
                continue
            sample = dict(sample_id=sid, prompt='Question ' + sid,
                          reference_answer={'answer': sid}, context={}, metadata={})
            if kind == 'content_mismatch' and side == 'candidate':
                sample['prompt'] += ' changed'
            samples.append(sample)
            score = b if side == 'baseline' else c
            if score is not None:
                records.append(row(run, sid, score))
        manifests.append(dict(dataset_id=family, version=side, samples=samples))
    policies = {'policies': [dict(policy_id='exact', version='1'),
                             dict(policy_id='exact', version='2'),
                             dict(policy_id='other', version='1')]}
    runs = {'runs': [dict(run_id=run, model_id='shared-model', dataset_id=family,
                         dataset_version=side, policy_id='exact',
                         policy_version='2' if policy and side == 'candidate' else '1')
                     for side, run in [('baseline', 'left'), ('candidate', 'right')]]}
    data = {'datasets/z.json': manifests[0], 'datasets/a.json': manifests[1],
            'policies.json': policies, 'runs.json': runs, 'results.jsonl': records}
    truth = dict(labels=copy.deepcopy(labels), diagnostics=dict(zip(DIAGNOSTICS, [0]*4)))
    if diagnostics:
        truth['diagnostics'].update(diagnostics)
    return data, truth


def render(data):
    return {path: (b'\n \n' + b'\n'.join(enc(r) for r in value) + b'\n'
                   if path == 'results.jsonl' else enc(value))
            for path, value in data.items()}


def expected(truth, n=10, x=.5, swap=False):
    labels = truth['labels']
    if swap:
        rev = {'absent_from_baseline': 'absent_from_candidate',
               'absent_from_candidate': 'absent_from_baseline'}
        labels = [(sid, rev.get(k, k), c, b) for sid, k, b, c in labels]
    counts = {key: sum(k == key for _, k, _, _ in labels) for key in EXCLUSIONS}
    paired = [(sid, b, c) for sid, k, b, c in labels if k == 'paired']
    p = len(paired)
    ratio = lambda a, b: round(a / b, 8) if b else None
    sides = []
    sizes = []
    for index, run, absent in [(2, 'right' if swap else 'left', 'absent_from_baseline'),
                               (3, 'left' if swap else 'right', 'absent_from_candidate')]:
        size = sum(k != absent for _, k, _, _ in labels)
        scores = [item[index] for item in labels if item[1] != absent and item[index] is not None]
        sizes.append(size)
        sides.append(dict(run_id=run, dataset_samples=size, valid_samples=len(scores),
                          accuracy=ratio(sum(scores), len(scores)),
                          completion_coverage=ratio(len(scores), size)))
    transitions = dict(both_pass=0, both_fail=0, improved=0, regressed=0)
    names = {(1, 1): 'both_pass', (0, 0): 'both_fail', (0, 1): 'improved', (1, 0): 'regressed'}
    for _, b, c in paired:
        transitions[names[b, c]] += 1
    status = ('no_overlap' if not p else 'comparable'
              if p >= n and all(p / size >= x for size in sizes) else 'insufficient_overlap')
    comparison = dict(status=status, union_samples=len(labels), paired_samples=p,
                      baseline_accuracy=ratio(sum(b for _, b, _ in paired), p),
                      candidate_accuracy=ratio(sum(c for _, _, c in paired), p),
                      accuracy_delta=ratio(transitions['improved'] - transitions['regressed'], p),
                      baseline_coverage=ratio(p, sizes[0]), candidate_coverage=ratio(p, sizes[1]),
                      min_pairs=n, min_coverage=float(x), transitions=transitions,
                      paired_sample_ids=sorted(sid for sid, _, _ in paired))
    return dict(schema_version='1.0', baseline=sides[0], candidate=sides[1],
                comparison=comparison, exclusions=counts, diagnostics=truth['diagnostics'])


def permuted(data, seed=19):
    rng = random.Random(seed)
    def alter(value):
        if isinstance(value, dict):
            items = list(value.items())
            rng.shuffle(items)
            return {k: alter(v) for k, v in items}
        if isinstance(value, list):
            values = [alter(v) for v in value]
            # Evaluation-content arrays must retain their order.
            return values
        return value
    result = alter(copy.deepcopy(data))
    for path, value in result.items():
        if path.startswith('datasets/'):
            rng.shuffle(value['samples'])
        elif path == 'results.jsonl':
            rng.shuffle(value)
        elif path == 'runs.json':
            rng.shuffle(value['runs'])
        elif path == 'policies.json':
            rng.shuffle(value['policies'])
    result['datasets/renamed-first.json'] = result.pop('datasets/z.json')
    result['datasets/renamed-second.json'] = result.pop('datasets/a.json')
    return result
