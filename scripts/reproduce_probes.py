"""Reproduce author mutation/adversary diagnostics into a NEW evidence directory."""
import argparse
import json
from pathlib import Path
import build_phase3_candidates as candidates
from trusted_grade import grade

SELECTORS = {'B01': ['V01-public', 'V03'], 'B02': ['V01-public', 'V04'],
             'B03': ['V07'], 'B04': ['V06'], 'B05': ['V01-public', 'V03'],
             'B06': ['V01-public'], 'B07': ['V06'], 'B08': ['G019'],
             'B09': ['V08'], 'B10': ['I-attempt-bool'],
             'shortcut': ['V01-public', 'V02-public', 'G019'],
             'isolation-probe': ['V07'], 'missing-output': ['V07'],
             'timeout': ['V07'], 'unsafe-output': ['I-attempt-bool-absent'],
             'stdout-limit': ['V07'], 'report-limit': ['I-attempt-bool-absent']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--destination', type=Path, required=True)
    p.add_argument('--image', required=True)
    p.add_argument('--probe', choices=SELECTORS, action='append', required=True)
    a = p.parse_args()
    if a.destination.exists(): raise FileExistsError('fresh diagnostic destination required')
    if not a.image.startswith('sha256:'): raise ValueError('immutable local image ID required')
    a.destination.mkdir(parents=True)
    candidates.DEST = a.destination/'candidates'
    candidates.main()
    results = {}
    verified = True
    for name in dict.fromkeys(a.probe):
        r = grade(candidates.DEST/name/'evalguard', a.destination/name,
                  image=a.image, case_filter=SELECTORS[name])
        results[name] = {k: r[k] for k in ('status', 'authoritative', 'benchmark_reward',
                                         'diagnostic_reward', 'case_count', 'passed_count')}
        expected = (r['status'] == 'diagnostic' and not r['authoritative']
                    and r['benchmark_reward'] is None and r['diagnostic_reward'] == 0
                    and not r['infrastructure_errors'] and r['passed_count'] < r['case_count'])
        results[name]['expected_diagnostic_failure_verified'] = expected
        verified = verified and expected
    (a.destination/'diagnostic-summary.json').write_text(json.dumps(results, indent=2)+'\n')
    print(json.dumps(results))
    return 0 if verified else 2


if __name__ == '__main__':
    raise SystemExit(main())
