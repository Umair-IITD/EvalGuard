"""Explicit private operator submission export. This is NEVER a solver bundle."""
import argparse
import ast
import hashlib
import json
import re
import sys
from pathlib import Path
from container_case import relative

ROOT = Path(__file__).resolve().parents[1]
TASK = 'tasks/eval-comparability-repair/'
SCRIPTS = (
    'trusted_grade', 'candidate_executor', 'container_case', 'execution_policy',
    'phase3_validation', 'calibration_protocol', 'calibration_state', 'calibration_grade',
    'calibration_process', 'evidence_paths', 'check_actual_vm_readiness',
    'check_infrastructure_corrections', 'check_guest_supervisor', 'build_supervisor_bundle', 'export_solver_bundle',
    'export_submission', 'solver_preflight', 'vm_solver_transport', 'vm_guest', 'vm_preflight',
    'run_calibration', 'check_calibration_harness', 'check_vm_transport',
    'check_remediation_local', 'check_remediation_regressions', 'build_phase3_candidates', 'reproduce_probes',
)
DOCS = ('docs/ENGINEERING_CONTRACT.md', 'docs/PHASE3_REMEDIATION_BRIEF.md',
        'docs/PHASE4_EXECUTION_BRIEF.md', 'docs/VM_SOLVER_HARNESS.md',
        'docs/guest-runtime/PROTECTED_SUPERVISOR_DESIGN.md',
        'README.md', 'TIME_LOG.md', TASK+'README.md')
QC = 'quality_control/'
REMEDIATION = QC+'phase3_remediation/'
QC_FILES = ('phase2-receipt.json', 'main-expected.json', 'clean-expected.json',
            'ACCEPTANCE_MATRIX.md', 'PHASE3_VALIDATION.md', 'PHASE3_REVIEW.md',
            'HARBOR_SCHEMA.md', 'HARBOR_LIFECYCLE.md', 'STARTER_DEFECTS.md', 'SUBMISSION_ALLOWLIST.md')
REMEDIATION_FILES = ('REMEDIATION_REPORT.md', 'REVIEW.md', 'runtime-checks.json',
    'runtime-progress.json', 'final-integrity-checks.json', 'final-patch-source-identities.json',
    'applied-manifest-check.json', 'actual-copy-diagnostics.json', 'original-image-inventory.json',
    'public-export.json', 'public-export-persistent.json', 'export-byte-regression.json', 'mock-regressions.json',
    'mock-disk-pressure.json', 'disk-quota-probe.json', 'probe-assertion-check.json',
    'extra-runtime-probes.json', 'solver-preflight.json', 'final-review.json',
    'disk-observations.jsonl', 'host-disk-observations.jsonl', 'trusted-tests-after-probes.json',
    'PHASE3PLUSPLUS_COMPLETION.md')
RUNS = ('default-clean', 'default-cli-clean', 'unicode', 'invalid-absence', 'baseline-a',
        'baseline-b', 'oracle-a', 'oracle-b', 'shortcut', 'id-only', 'isolation-probe',
        'unsafe-output', 'missing-output', 'controlled-timeout', 'signal-style-invalid',
        'stdout-limit', 'report-limit')
REFERENCE = ('__init__', '__main__', 'cli', 'loader', 'validation', 'attempts',
             'compatibility', 'metrics', 'report')
FIXTURES = ('runs.json', 'results.jsonl', 'policies.json', 'main-expected.json',
            'clean-expected.json', 'datasets/example-v1.json', 'datasets/example-v2.json',
            'datasets/control.json')
FORBIDDEN = {'.git', '.codex', '.agents', '.claude-flow', 'node_modules', '__pycache__',
             'patch-backup', 'candidates', 'probe-packages', '.venv'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def selected_paths(root=ROOT):
    root = Path(root)
    phase2=json.loads((root/QC/'phase2-receipt.json').read_text())
    raw_public = phase2['public_source_sha256']
    public = {name.replace('\\','/'): digest for name,digest in raw_public.items()}
    if len(public) != len(raw_public): raise ValueError('duplicate normalized frozen path')
    exact = {TASK+'environment/starter/evalguard/'+name+'.py' for name in REFERENCE}
    exact.update(TASK+'environment/starter/data/'+name for name in FIXTURES
                 if not name.endswith('-expected.json'))
    exact.update(TASK+name for name in ('environment/Dockerfile',
                                      'environment/.dockerignore', 'environment/starter/README.md'))
    if set(public) != exact or len(public) != 18:
        raise ValueError('unexpected frozen public-source allowlist')
    for name, expected_sha in public.items():
        relative(name)
        regular(root/name, root)
        if sha((root/name).read_bytes()) != expected_sha:
            raise ValueError('frozen public source changed: '+name)
    contract_path=root/'docs/ENGINEERING_CONTRACT.md'
    regular(contract_path,root)
    contract=contract_path.read_bytes()
    if sha(contract)!=phase2['contract_sha256']:raise ValueError('contract changed')
    instruction_path=root/TASK/'instruction.md'
    regular(instruction_path,root)
    expected_instruction=(contract.decode('utf-8').split('## 6. Public task instruction (use verbatim)\n\n',1)[1]
        .split('\n## 7. Acceptance matrix',1)[0].rstrip()+'\n').encode('utf-8')
    if instruction_path.read_bytes()!=expected_instruction:raise ValueError('public instruction changed')
    paths = set(public) | set(DOCS) | {TASK+'instruction.md'}
    paths.update('scripts/'+name+'.py' for name in SCRIPTS)
    paths.update('scripts/guest_runtime/'+name for name in ('policy.py','provider_events.py','systemd_control.py','service.py','server.py','worker.py','client.py','install.py','README.md','evalguard-supervisor.service'))
    paths.update(QC+name for name in QC_FILES)
    paths.update(REMEDIATION+name for name in REMEDIATION_FILES)
    paths.update(REMEDIATION+'solver-harness/'+name for name in
                 ('download-receipt.json', 'sandbox-canary-receipt.json'))
    paths.update(TASK+'solution/reference/evalguard/'+name+'.py' for name in REFERENCE)
    paths.update(TASK+name for name in ('task.toml', 'solution/solve.sh', 'tests/test.sh',
        'tests/test_behavior.py', 'tests/valid_cases.py', 'tests/invalid_cases.py',
        'tests/fixture_factory.py', 'tests/case_inventory.json', 'tests/fixtures/README.md'))
    paths.update(TASK+'tests/fixtures/public/'+name for name in FIXTURES)
    for run in RUNS:
        paths.update(REMEDIATION+run+'/'+name for name in ('results.json', 'reward.txt'))
        if (root/REMEDIATION/run/'diagnostic_reward.txt').is_file():
            paths.add(REMEDIATION+run+'/diagnostic_reward.txt')
    for name in ('solved-a', 'solved-b', 'solved-c', 'solved-d'):
        paths.add(REMEDIATION+name+'/apply.json')
    # Exact named Phase3++ receipts only; never recurse over all evidence or raw logs.
    for name in ('regressions-accepted.json', 'vm-regressions.json', 'review.json', 'preservation.json',
                 'export-verification.json', 'exported-cli-checks.json', 'exported-harness-regressions.json',
                 'grade-supervisor-deadline.json', 'grade-supervisor-complete.json',
                 'grade-complete/results.json', 'grade-complete/reward.txt', 'dry-run/synthetic-lifecycle.json'):
        p = REMEDIATION+'phase3plusplus/'+name
        if (root/p).is_file(): paths.add(p)
    return sorted(paths)


def regular(path, root):
    path = Path(path)
    root = Path(root).resolve()
    if root not in path.resolve().parents:
        raise ValueError('allowlisted path escapes submission root')
    for current in (path, *path.parents):
        if current.is_symlink() or getattr(current, 'is_junction', lambda: False)():
            raise ValueError('submission link/reparse point forbidden')
        if current == root: break
    if not path.is_file(): raise ValueError('missing/nonregular allowlisted file: '+str(path))
    if path.stat().st_nlink != 1: raise ValueError('submission hardlinks forbidden')


def secret_scan(data):
    text = data.decode('utf-8')
    patterns = (r'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----',
                r'\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}',
                r'\bBearer\s+[A-Za-z0-9._-]{24,}',
                r'"(?:access_token|refresh_token|id_token|password)"\s*:\s*"[^"\s]{12,}"')
    if any(re.search(pattern, text) for pattern in patterns):
        raise ValueError('possible credential material; export stopped for review')


def verify_inventory(destination, expected):
    destination = Path(destination)
    actual = {}
    for p in destination.rglob('*'):
        if p.is_dir() and not p.is_symlink(): continue
        regular(p, destination)
        relative = p.relative_to(destination).as_posix()
        if relative == 'SUBMISSION_INVENTORY.json': continue
        actual[relative] = sha(p.read_bytes())
    if actual != expected: raise ValueError('export inventory mismatch')
    return actual


def check_imports(destination, expected):
    """Parse all Python without importing candidate code or causing bytecode writes."""
    paths = [Path(destination)/p for p in expected if p.endswith('.py')]
    modules = {p.stem for p in paths}
    packages = {'evalguard'}
    checked = 0
    for p in paths:
        tree = ast.parse(p.read_text(encoding='utf-8'), filename=str(p))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): names = [n.name.split('.')[0] for n in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level: continue
                names = [node.module.split('.')[0]] if node.module else []
            else: continue
            for name in names:
                if name not in sys.stdlib_module_names and name not in modules | packages:
                    raise ValueError('missing/nonstdlib import: '+name+' in '+p.name)
            checked += 1
    return {'python_files_parsed': len(paths), 'import_nodes_checked': checked,
            'candidate_modules_executed': False}


def export(destination, root=ROOT):
    root = Path(root).resolve()
    destination = Path(destination).absolute()
    if destination.exists() or destination == root or root in destination.parents:
        raise ValueError('fresh destination outside authoring repository required')
    for p in destination.parents:
        if p.is_symlink() or getattr(p, 'is_junction', lambda: False)():
            raise ValueError('export ancestor link/reparse point forbidden')
    destination=destination.resolve()
    if destination.exists() or destination==root or root in destination.parents:
        raise ValueError('canonical destination must be new and outside authoring repository')
    selected = selected_paths(root)
    payload = {}
    for name in selected:
        relative(name)
        if any(part in FORBIDDEN or part.startswith('.env') for part in Path(name).parts):
            raise ValueError('forbidden allowlist entry')
        p = root/name
        regular(p, root)
        data = p.read_bytes()
        secret_scan(data)
        payload[name] = data
    # All sensitive-content checks finish before destination creation.
    destination.mkdir(parents=True)
    for name, data in payload.items():
        p = destination/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    expected = {p: sha(b) for p, b in payload.items()}
    verify_inventory(destination, expected)
    imports = check_imports(destination, expected)
    receipt = dict(purpose='PRIVATE trusted operator package; NEVER expose to solver',
                   published=False, license='pending author selection', file_count=len(expected),
                   files_sha256=expected, import_checks=imports,
                   limitations=['Content scan is defense in depth; explicit operator review required',
                                'Selected evidence is credential-scanned byte-for-byte, not automatically redacted',
                                'AST import scan is static; runtime and platform behavior require separate checks',
                                'Historical evidence is selected, not a full authoring archive',
                                'Future VM credentials/configuration/runtime receipts are not included'])
    (destination/'SUBMISSION_INVENTORY.json').write_text(json.dumps(receipt, indent=2)+'\n')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    result = export(args.destination)
    print(json.dumps({'file_count': result['file_count'], 'import_checks': result['import_checks']}))
