"""Sequential VM solver coordinator. Live use requires freeze, preflight and approval."""
import argparse
import json
import math
import tempfile
import time
import uuid
from contextlib import contextmanager
from evidence_paths import evidence_key
from datetime import datetime, timezone
from pathlib import Path
from calibration_state import (ROOT, aggregate, bundle_hashes, commit_row, grade_status,
    insist, load, trusted_path, validate_freeze, validate_vm_preflight, write_new)


@contextmanager
def coordinator_lock(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    lock = root/'.calibration.lock'
    with lock.open('x', encoding='utf-8') as handle:
        handle.write('Sequential coordinator active; never remove without checking its process.\n')
    try:
        yield
    finally:
        lock.unlink()


def dry_run(destination):
    """Exercise bookkeeping with synthetic data; never creates actual trial/grade records."""
    destination = Path(destination).resolve()
    insist('evaluation' not in destination.parts, 'dry-run cannot target actual evaluation paths')
    destination.mkdir(parents=True, exist_ok=False)
    states = ['reserved', 'workspace_created', 'bundle_verified', 'solver_started',
              'deadline', 'termination_verified', 'artifact_verified', 'synthetic_grade', 'cleanup_verified']
    result = dict(synthetic=True, benchmark_result=False, actual_model_request=False,
                  actual_vm_connection=False, authoritative=False, benchmark_reward=None,
                  states=states, limitation='Lifecycle simulation only; not runtime/isolation proof')
    write_new(destination/'synthetic-lifecycle.json', result)
    return result


def require_budget(remaining, grade_reserve=1200, submission_reserve=120):
    insist(type(remaining) in (int, float) and math.isfinite(remaining), 'finite remaining budget required')
    insist(remaining >= 600+grade_reserve+submission_reserve,
           'insufficient authorized time for solve, grading reserve and submission')


def execute_trial(freeze_path, public_bundle, vm_preflight, vm_config, output,
                  manifest, *, runtime_checks=None, remaining_seconds=None,
                  transport_factory=None, grade_function=None):
    """No callback or VM contact occurs until every trusted gate has passed."""
    f = validate_freeze(freeze_path, public_bundle, runtime_checks)
    require_budget(remaining_seconds)
    from vm_solver_transport import VMConfig, Transport
    config = VMConfig.from_dict(load(vm_config))
    verified = validate_vm_preflight(vm_preflight, f, config.fingerprint())
    output = Path(output).resolve()
    insist(ROOT in output.parents, 'actual evidence must stay in trusted author repository')
    manifest = Path(manifest).resolve()
    insist(ROOT in manifest.parents, 'manifest must stay in trusted author repository')
    if manifest.exists():
        previous = load(manifest)
        insist(previous.get('freeze_id') == f['freeze_id'], 'manifest freeze mismatch')
    transport = (transport_factory or Transport)(config)
    output.mkdir(parents=True, exist_ok=True)
    run_id = 'codex-'+uuid.uuid4().hex
    session_id = 'session-'+uuid.uuid4().hex
    evidence = output/run_id
    evidence.mkdir()
    row = dict(run_id=run_id, session_id=session_id, synthetic=False,
               status='invalid', reason='trial not completed', provider_session_id=None,
               model_id=config.model, model_version='unavailable', harness='Codex CLI over SSH',
               harness_version=config.codex_version, reasoning_effort=config.effort,
               solver_budget_seconds=600, public_bundle_sha256=f['public_bundle_sha256'],
               instruction_sha256=f['public_bundle_hashes']['instruction.md'],
               solver_isolation_verified=False, started_utc=datetime.now(timezone.utc).isoformat())
    write_new(evidence/'reservation.json', row)
    trial = None
    started = time.monotonic()
    try:
        actual_runtime=transport.check_connection()
        write_new(evidence/'runtime.json',actual_runtime)
        from calibration_protocol import fingerprint
        insist(actual_runtime.get('synthetic') is False and actual_runtime.get('status')=='passed'
               and fingerprint(actual_runtime.get('interpreter_identity',{}))==verified.get('runtime_identity_sha256'),
               'deployed runtime identity differs from preflight')
        trial = transport.create_trial(session_id)
        write_new(evidence/'workspace.json', trial)
        insist(trial.get('synthetic') is False, 'synthetic workspace forbidden')
        transfer = transport.upload_bundle(trial, public_bundle, f['public_bundle_hashes'])
        write_new(evidence/'transfer.json', transfer)
        insist(transfer.get('synthetic') is False and transfer.get('status') == 'passed'
               and transfer.get('files_sha256') == f['public_bundle_hashes'], 'public transfer not verified')
        # Include the exact approved instruction and the same public transport notes each time.
        prompt = (Path(public_bundle)/'instruction.md').read_text(encoding='utf-8')
        prompt += '\n\n'+(Path(public_bundle)/'RUNNER_NOTES.md').read_text(encoding='utf-8')
        result = transport.run_solver(trial, prompt, deadline=600)
        write_new(evidence/'solver.json', result)
        insist(result.get('synthetic') is False and result.get('termination_verified') is True,
               'guest process termination unverified')
        insist(result.get('status') in ('completed', 'deadline') and result.get('provider_ok') is True,
               'provider/tool execution failed or is unverified')
        if config.backend=='systemd-v1':
            insist(result.get('outcome_classification')==result.get('status'), 'missing protected outcome classification')
            if result['status']=='completed':
                insist(result.get('normal_turn_completed') is True, 'normal completed model turn unverified')
            else:
                insist(result.get('deadline_attribution')=='systemd-runtime-600', 'fixed solver deadline unverified')
        insist(result.get('harness_version') == config.codex_version, 'actual Codex version mismatch')
        insist(result.get('model_id') == config.model, 'actual model does not match fixed request')
        provider_id=result.get('provider_session_id')
        insist(isinstance(provider_id,str) and bool(provider_id.strip()), 'missing actual provider session')
        if manifest.exists():
            insist(all(old.get('provider_session_id')!=provider_id for old in load(manifest)['trials']),
                   'duplicate provider session')
        row.update(provider_session_id=provider_id,
                   model_id=result['model_id'], model_version=result.get('model_version', 'unavailable'),
                   harness_version=result['harness_version'], solver_isolation_verified=True,
                   solve_status=result['status'])
        collected = transport.retrieve_candidate(trial, evidence/'candidate/evalguard')
        write_new(evidence/'collection.json', collected)
        insist(collected.get('synthetic') is False and collected.get('status') == 'passed',
               'candidate transfer failed')
        package_hashes = bundle_hashes(evidence/'candidate/evalguard')
        insist(package_hashes == collected.get('package_hashes'), 'collected package hashes disagree')
        # Revalidate source, public bytes and evidence immediately before authoritative grading.
        validate_freeze(freeze_path, public_bundle, runtime_checks)
        validate_vm_preflight(vm_preflight, f, config.fingerprint())
        insist(remaining_seconds-(time.monotonic()-started) >= 1320,
               'insufficient remaining grading/submission reserve')
        cleanup = transport.cleanup(trial)
        write_new(evidence/'cleanup.json', cleanup)
        insist(cleanup.get('synthetic') is False and cleanup.get('termination_verified') is True
               and cleanup.get('status') == 'passed',
               'guest cleanup not verified')
        trial = None
        if grade_function is None:
            from calibration_grade import supervised_grade
            supervised = supervised_grade(evidence/'candidate/evalguard', evidence/'grade',
                f['identity']['image_id'], remaining_seconds-(time.monotonic()-started)-120)
            write_new(evidence/'grade-supervision.json', supervised)
            if not (supervised.get('worker_termination_verified') is True
                    and supervised.get('container_cleanup_verified') is True):
                write_new(ROOT/'evaluation/.calibration-needs-cleanup.json',
                          {'reason': 'Grading worker/container cleanup unverified', 'run_id': run_id})
                raise ValueError('grading cleanup unverified')
            if supervised.get('status') != 'completed':
                row.update(status='unresolved', reason='overall grading deadline/capture limit')
                return row
        else:
            grade_function(evidence/'candidate/evalguard', evidence/'grade',
                           image=f['identity']['image_id'], mode='staged', timeout=30, workers=4, batch_size=8)
        status, reason = grade_status(evidence/'grade/results.json', f, package_hashes)
        row.update(status=status, package_hashes=package_hashes,
                   grade_receipt=evidence_key(evidence/'grade/results.json', ROOT))
        if reason: row['reason'] = reason
        else: row.pop('reason', None)
    except Exception as exc:
        # Do not record arbitrary exception text: remote/candidate text can contain credentials.
        row.update(status='invalid', reason='trusted lifecycle failure: '+type(exc).__name__)
    finally:
        if trial is not None:
            try:
                cleanup = transport.cleanup(trial)
                write_new(evidence/'cleanup-recovery.json', cleanup)
                if cleanup.get('synthetic') is not False or cleanup.get('status') != 'passed' \
                        or cleanup.get('termination_verified') is not True:
                    row.update(status='invalid', reason='guest cleanup unverified')
                    write_new(ROOT/'evaluation/.calibration-needs-cleanup.json',
                              {'reason':'Guest cleanup unverified','run_id':run_id})
            except Exception:
                row.update(status='invalid', reason='guest cleanup failed; operator intervention required')
                marker=ROOT/'evaluation/.calibration-needs-cleanup.json'
                if not marker.exists():
                    write_new(marker, {'reason':'Guest cleanup failed','run_id':run_id})
        row.update(finished_utc=datetime.now(timezone.utc).isoformat(),
                   elapsed_seconds=round(time.monotonic()-started, 3))
        write_new(evidence/'trial.json', row)
        commit_row(manifest, f, row)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dry-run', type=Path)
    p.add_argument('--live-approved', action='store_true', help='Use only after separate author approval')
    p.add_argument('--freeze', type=Path)
    p.add_argument('--public-bundle', type=Path)
    p.add_argument('--vm-config', type=Path)
    p.add_argument('--vm-preflight', type=Path)
    p.add_argument('--runtime-checks', type=Path)
    p.add_argument('--remaining-seconds', type=float,
                   help='Actual remaining separately authorized assessment budget; minimum1920')
    p.add_argument('--output', type=Path, default=ROOT/'evaluation/runs')
    p.add_argument('--manifest', type=Path, default=ROOT/'evaluation/trial_manifest.json')
    a = p.parse_args()
    if a.dry_run:
        insist(not a.live_approved, 'dry-run/live options are mutually exclusive')
        print(json.dumps(dry_run(a.dry_run)))
        return 0
    insist(a.live_approved, 'live solver trials require separate explicit author authorization')
    insist(not (ROOT/'evaluation/.calibration-needs-cleanup.json').exists(),
           'prior worker cleanup requires trusted operator intervention')
    insist(all((a.freeze, a.public_bundle, a.vm_config, a.vm_preflight, a.runtime_checks)),
           'missing live configuration')
    with coordinator_lock(ROOT/'evaluation'):
        row = execute_trial(a.freeze, a.public_bundle, a.vm_preflight, a.vm_config,
                            a.output, a.manifest, runtime_checks=a.runtime_checks,
                            remaining_seconds=a.remaining_seconds)
        # Existing helper excludes invalid/unresolved rows from all pass@k denominators.
        summary = aggregate(a.freeze, a.manifest)
        write_new(a.manifest.parent/('summary-'+uuid.uuid4().hex+'.json'), summary)
    print(json.dumps({'run_id': row['run_id'], 'status': row['status']}))
    return 0 if row['status'] == 'graded' else 2


if __name__ == '__main__':
    raise SystemExit(main())
