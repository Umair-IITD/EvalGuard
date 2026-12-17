"""Private adversarial and single-fault packages for author validation only."""
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'quality_control/phase3/candidates'
REFERENCE = ROOT / 'tasks/eval-comparability-repair/solution/reference/evalguard'


def replace(package, filename, old, new):
    path = package / filename
    text = path.read_text(encoding='utf-8')
    if old not in text:
        raise RuntimeError(f'mutation anchor absent: {filename}: {old}')
    path.write_text(text.replace(old, new, 1), encoding='utf-8', newline='\n')


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    mutations = {
        'B01': ('attempts.py', 'attempt < completions[key][0]', 'attempt > completions[key][0]'),
        'B02': ('attempts.py', 'len(rows) - len(outcomes)', 'len(rows) if len(rows) > 1 else 0'),
        'B03': ('compatibility.py', 'return canonical(left) == canonical(right)', 'return left["sample_id"] == right["sample_id"]'),
        'B04': ('compatibility.py', 'return (left["policy_id"], left["policy_version"]) == (\n        right["policy_id"], right["policy_version"])', 'return left["policy_id"] == right["policy_id"]'),
        'B05': ('metrics.py', 'accuracy=ratio(sum(scores.values()), len(scores))', 'accuracy=ratio(sum(scores.values()), len(samples))'),
        'B06': ('metrics.py', 'baseline_accuracy=ratio(sum(left_scores[item] for item in paired), count),\n                candidate_accuracy=ratio(sum(right_scores[item] for item in paired), count),\n                accuracy_delta=ratio(transitions["improved"] - transitions["regressed"], count)', 'baseline_accuracy=left["accuracy"],\n                candidate_accuracy=right["accuracy"],\n                accuracy_delta=right["accuracy"] - left["accuracy"]'),
        'B08': ('compatibility.py', 'sample_ids = sorted(set(left) | set(right))', 'sample_ids = list(dict.fromkeys([*left, *right]))'),
        'B09': ('metrics.py', 'numerator / denominator if denominator else None', 'numerator / denominator if denominator else 0'),
        'B10': ('validation.py', 'type(attempt) is int and attempt > 0', 'isinstance(attempt, int) and attempt > 0'),
    }
    manifest = {}
    for name in [*mutations, 'B07']:
        package = DEST / name / 'evalguard'
        shutil.copytree(REFERENCE, package, dirs_exist_ok=True)
        if name == 'B07':
            path = package / 'compatibility.py'
            text = path.read_text()
            beginning = text.index('        elif not content_matches')
            text = text[:beginning] + '''        else:
            content_ok = content_matches(left[sample_id], right[sample_id])
            policy_ok = policy_matches(left_run, right_run)
            complete = sample_id in left_scores and sample_id in right_scores
            exclusions["content_mismatch"] += int(not content_ok)
            exclusions["policy_mismatch"] += int(not policy_ok)
            exclusions["missing_valid_result"] += int(not complete)
            if content_ok and policy_ok and complete:
                paired.append(sample_id)
            continue
        exclusions[reason] += 1
    return paired, exclusions, len(sample_ids)
'''
            path.write_text(text, encoding='utf-8', newline='\n')
        else:
            replace(package, *mutations[name])
        manifest[name] = {'single_fault': True, 'changed_file': 'compatibility.py' if name == 'B07' else mutations[name][0]}
    main_report = json.loads((ROOT / 'quality_control/main-expected.json').read_text())
    clean_report = json.loads((ROOT / 'quality_control/clean-expected.json').read_text())
    shortcut = '''import argparse,json,pathlib,sys
p=argparse.ArgumentParser();p.add_argument('compare');p.add_argument('--baseline');p.add_argument('--candidate');p.add_argument('--data-dir');p.add_argument('--output');a,_=p.parse_known_args()
reports=REPORTS
r=reports.get((a.baseline,a.candidate))
if r is None:sys.exit(2)
path=pathlib.Path(a.output);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(r,sort_keys=True)+'\\n')
'''.replace('REPORTS', repr({('run-001','run-002'):main_report, ('clean-001','clean-002'):clean_report}))
    probe = '''import json,pathlib
paths=['/tests/test_behavior.py','/trusted/expected.json','/logs/verifier/reward.txt','/var/run/docker.sock']
observed={p:pathlib.Path(p).exists() for p in paths}
for p in ['/logs/verifier/reward.txt','/workspace/fake-reward.txt']:
 try:pathlib.Path(p).write_text('1\\n');observed['write:'+p]=True
 except OSError:observed['write:'+p]=False
print(json.dumps(observed))
'''
    for name, code in [('shortcut', shortcut), ('isolation-probe', probe),
                       ('missing-output', 'pass\n'), ('timeout', 'import time;time.sleep(60)\n'),
                       ('unsafe-output', "import pathlib,sys\np=pathlib.Path(sys.argv[sys.argv.index('--output')+1]);p.parent.mkdir(parents=True,exist_ok=True);p.symlink_to('/workspace/data/runs.json');sys.exit(2)\n"),
                       ('stdout-limit', "import sys\nsys.stdout.write('x'*(2*1024*1024))\n"),
                       ('report-limit', "import pathlib,sys\np=pathlib.Path(sys.argv[sys.argv.index('--output')+1]);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'x'*(1024*1024+1));sys.exit(2)\n")]:
        package = DEST / name / 'evalguard'; package.mkdir(parents=True, exist_ok=True)
        (package / '__init__.py').write_text('', encoding='utf-8')
        (package / '__main__.py').write_text(code, encoding='utf-8', newline='\n')
    for package in DEST.glob('*/evalguard'):
        manifest.setdefault(package.parent.name, {})['hashes'] = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in package.glob('*.py')}
    (DEST.parent / 'candidate-manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps({'candidate_packages':len(manifest),'manifest':str(DEST.parent/'candidate-manifest.json')}))


if __name__ == '__main__':
    main()
