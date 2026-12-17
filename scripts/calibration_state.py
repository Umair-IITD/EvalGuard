"""Trusted calibration gates and append-only trial bookkeeping; no solver calls."""
import json
import uuid
from pathlib import Path
from calibration_protocol import (ROOT, TASK, aggregate, current_identity, digest,
    fingerprint, hashes, insist, load, trusted_path, verify_frozen_public, verify_grade)
from container_case import package_files
from evidence_paths import evidence_key, serialized_path, evidence_links


def write_new(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as handle:
        json.dump(data, handle, sort_keys=True, indent=2, allow_nan=False)
        handle.write('\n')


def bundle_hashes(bundle):
    return {name: __import__('hashlib').sha256(data).hexdigest()
            for name, data in package_files(Path(bundle)).items()}


def validate_freeze(path, bundle, runtime_checks=None):
    """Recheck evidence as well as source. Never creates or repairs a freeze."""
    f = load(trusted_path(path))
    insist(f.get('synthetic') is not True, 'synthetic freeze forbidden')
    insist(fingerprint({k: v for k, v in f.items() if k != 'freeze_id'}) == f['freeze_id'],
           'freeze fingerprint mismatch')
    insist(current_identity(f['identity']['image_id']) == f['identity'], 'frozen source drift')
    verify_frozen_public(f)
    insist(hashes(TASK/'environment/starter/evalguard') == f['starter_package_hashes'], 'starter drift')
    insist(hashes(TASK/'solution/reference/evalguard') == f['reference_package_hashes'], 'reference drift')
    insist(f['solver_budget_seconds'] == 600 and f['workers'] == 4 and f['batch_size'] == 8,
           'unexpected frozen execution settings')
    insist(bundle_hashes(bundle) == f['public_bundle_hashes'], 'public bundle drift')
    insist(len(f['public_bundle_hashes']) == 18, 'public inventory must contain exactly 18 files')
    insist(fingerprint(f['public_bundle_hashes']) == f['public_bundle_sha256'], 'bundle digest mismatch')
    insist(bool(f['qc_receipts']) and bool(f['preflight_evidence']), 'missing frozen evidence')
    for p, sha in f['qc_receipts'].items():
        insist(digest(serialized_path(p, ROOT)) == sha, 'QC evidence drift: '+p)
    from calibration_protocol import REQUIRED_PREFLIGHT
    insist(set(f['preflight_evidence']) == set(REQUIRED_PREFLIGHT), 'incomplete frozen preflight')
    for name, rows in f['preflight_evidence'].items():
        insist(bool(rows), 'empty frozen preflight evidence: '+name)
        for p, sha in rows.items():
            insist(digest(serialized_path(p, ROOT)) == sha, 'preflight evidence drift: '+p)
    insist(runtime_checks is not None, 'actual runtime-check manifest path required')
    runtime_checks = trusted_path(runtime_checks)
    insist(digest(runtime_checks) == f['preflight_sha256'], 'runtime-check manifest drift')
    checks = load(runtime_checks)['checks']
    insist(set(checks) == set(REQUIRED_PREFLIGHT), 'runtime-check manifest incomplete')
    for name in REQUIRED_PREFLIGHT:
        row = checks[name]
        insist(row.get('passed') is True, 'runtime gate failed: '+name)
        linked = evidence_links(row.get('evidence', []), ROOT)
        insist(linked == f['preflight_evidence'][name], 'runtime evidence links changed: '+name)
    return f


def validate_vm_preflight(path, freeze, config_sha256):
    path = trusted_path(path)
    r = load(path)
    insist(r.get('synthetic') is False and r.get('status') == 'passed', 'actual passing VM preflight required')
    insist(r.get('solver_transport_verified') is True and r.get('solver_isolation_verified') is True,
           'VM transport/isolation unverified')
    insist(r.get('config_sha256') == config_sha256, 'VM configuration differs from preflight')
    from vm_preflight import REQUIRED
    checks = r.get('checks', {})
    insist(set(checks) == set(REQUIRED) and all(v.get('passed') is True for v in checks.values()),
           'VM behavioral probe coverage incomplete')
    name = evidence_key(path, ROOT)
    for gate in ('solver_transport', 'solver_isolation'):
        insist(freeze['preflight_evidence'][gate].get(name) == digest(path),
               'actual VM preflight must be bound into freeze: '+gate)
    return r


def validate_row(row, previous):
    insist(row.get('synthetic') is not True, 'synthetic result cannot enter actual manifest')
    for field in ('run_id', 'session_id'):
        insist(isinstance(row.get(field), str) and bool(row[field]), 'missing '+field)
        insist(all(r[field] != row[field] for r in previous), 'duplicate '+field)
    if row.get('provider_session_id'):
        insist(all(r.get('provider_session_id') != row['provider_session_id'] for r in previous),
               'duplicate provider session')
    if row.get('status') == 'graded':
        insist(row.get('solver_isolation_verified') is True, 'unverified solver')
        provider_id = row.get('provider_session_id')
        insist(isinstance(provider_id, str) and bool(provider_id.strip()), 'missing provider session')
        path = serialized_path(row['grade_receipt'], ROOT)
        for old in previous:
            if old.get('grade_receipt'):
                other = serialized_path(old['grade_receipt'], ROOT)
                insist(path != other and digest(path) != digest(other), 'duplicate grade identity')
    else:
        insist(row.get('status') in ('invalid', 'unresolved') and bool(row.get('reason')),
               'excluded trial requires status and reason')


def commit_row(manifest, freeze, row):
    """Caller holds exclusive coordinator lock; retain every prior manifest version."""
    manifest = Path(manifest)
    old = load(manifest) if manifest.exists() else {'freeze_id': freeze['freeze_id'], 'trials': []}
    insist(old.get('freeze_id') == freeze['freeze_id'], 'manifest freeze mismatch')
    validate_row(row, old['trials'])
    new = {'freeze_id': old['freeze_id'], 'trials': [*old['trials'], row]}
    if manifest.exists():
        write_new(manifest.parent/'manifest-history'/(uuid.uuid4().hex+'.json'), old)
    temporary = manifest.with_name(manifest.name+'.'+uuid.uuid4().hex+'.tmp')
    write_new(temporary, new)
    temporary.replace(manifest)
    return new


def grade_status(receipt_path, freeze, package_hashes):
    r = load(receipt_path)
    if r.get('synthetic') is True:
        raise ValueError('synthetic grade forbidden')
    if r.get('status') in ('invalid', 'unresolved'):
        return r['status'], 'trusted grader: '+r['status']
    verify_grade(receipt_path, freeze['identity'], package_hashes)
    return 'graded', None
