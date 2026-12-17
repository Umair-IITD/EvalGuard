"""Deterministic harness regressions. All transport/model fixtures are SYNTHETIC."""
import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
import calibration_state as state
import run_calibration as coordinator
from calibration_protocol import fingerprint, pass_metrics
from container_case import archive, package_files, unpack
from execution_policy import summarize_cases

ROOT = Path(__file__).resolve().parents[1]


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='evalguard-harness-synthetic-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def save(self, name, value):
        p = self.root/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(value))
        return p

    def test_dry_run_explicitly_nonbenchmark(self):
        r = coordinator.dry_run(self.root/'dry')
        self.assertTrue(r['synthetic'])
        self.assertFalse(r['actual_model_request'])
        self.assertIsNone(r['benchmark_reward'])
        self.assertIn('termination_verified', r['states'])

    def test_dry_run_refuses_actual_evaluation_path(self):
        with self.assertRaises(ValueError): coordinator.dry_run(self.root/'evaluation/run')

    def test_dry_run_refuses_overwrite(self):
        coordinator.dry_run(self.root/'dry')
        with self.assertRaises(FileExistsError): coordinator.dry_run(self.root/'dry')

    def test_lock_excludes_second_coordinator(self):
        with coordinator.coordinator_lock(self.root):
            with self.assertRaises(FileExistsError):
                with coordinator.coordinator_lock(self.root): pass
        self.assertFalse((self.root/'.calibration.lock').exists())

    def test_missing_freeze_refuses_before_transport(self):
        factory = unittest.mock.Mock()
        with self.assertRaises(ValueError):
            coordinator.execute_trial(self.root/'absent', self.root, self.root, self.root,
                                      self.root, self.root/'manifest', transport_factory=factory)
        factory.assert_not_called()

    def test_synthetic_freeze_refused(self):
        p = self.save('synthetic-freeze.json', {'synthetic': True})
        with patch.object(state, 'trusted_path', return_value=p):
            with self.assertRaisesRegex(ValueError, 'synthetic'): state.validate_freeze(p, self.root)

    def test_bad_freeze_fingerprint_refused(self):
        p = self.save('bad-freeze.json', {'freeze_id': 'wrong'})
        with patch.object(state, 'trusted_path', return_value=p):
            with self.assertRaisesRegex(ValueError, 'fingerprint'): state.validate_freeze(p, self.root)

    def test_source_identity_drift_refused(self):
        f = {'identity': {'image_id': 'test-only'}, 'freeze_id': None}
        f['freeze_id'] = fingerprint({'identity': f['identity']})
        p = self.save('drift.json', f)
        with patch.object(state, 'trusted_path', return_value=p), \
             patch.object(state, 'current_identity', return_value={'changed': True}):
            with self.assertRaisesRegex(ValueError, 'source drift'): state.validate_freeze(p, self.root)

    def test_public_bundle_hashes_change_on_byte_drift(self):
        p = self.root/'bundle'; p.mkdir(); (p/'instruction.md').write_bytes(b'one')
        before = state.bundle_hashes(p)
        (p/'instruction.md').write_bytes(b'two')
        self.assertNotEqual(before, state.bundle_hashes(p))

    def test_incomplete_passing_staged_is_unresolved(self):
        r = summarize_cases(['a', 'b'], [{'case_id': 'a', 'passed': True}], [{'case_id': 'a'}], 'staged')
        self.assertEqual(r['status'], 'unresolved')
        self.assertFalse(r['authoritative'])

    def test_genuine_staged_failure_authoritative(self):
        r = summarize_cases(['a', 'b'], [{'case_id': 'a', 'passed': False}], [{'case_id': 'a'}], 'staged')
        self.assertEqual(r['benchmark_reward'], 0)
        self.assertTrue(r['authoritative'])
        self.assertEqual(r['unexecuted_case_ids'], ['b'])

    def test_full_469_success_required(self):
        ids = ['synthetic-'+str(i) for i in range(469)]
        cases = [{'case_id': i, 'passed': True} for i in ids]
        executions = [{'case_id': i} for i in ids]
        self.assertEqual(summarize_cases(ids, cases, executions, 'full')['benchmark_reward'], 1)
        self.assertIsNone(summarize_cases(ids, cases[:-1], executions[:-1], 'full')['benchmark_reward'])

    def test_diagnostic_never_authoritative(self):
        r = summarize_cases(['a'], [{'case_id': 'a', 'passed': True}], [{'case_id': 'a'}], 'diagnostic')
        self.assertEqual(r['diagnostic_reward'], 1)
        self.assertIsNone(r['benchmark_reward'])

    def test_infrastructure_error_excluded(self):
        r = summarize_cases(['a'], [{'case_id': 'a', 'passed': False}],
                            [{'case_id': 'a', 'infrastructure_error': 'synthetic outage'}], 'staged')
        self.assertEqual(r['status'], 'invalid')

    def test_duplicate_execution_invalid(self):
        r = summarize_cases(['a'], [{'case_id': 'a', 'passed': True}],
                            [{'case_id': 'a'}, {'case_id': 'a'}], 'full')
        self.assertEqual(r['status'], 'invalid')

    def test_synthetic_row_never_actual(self):
        with self.assertRaisesRegex(ValueError, 'synthetic'):
            state.validate_row({'synthetic': True}, [])

    def test_duplicate_run_and_session(self):
        old = {'run_id': 'run-one', 'session_id': 'session-one'}
        for field in ('run_id', 'session_id'):
            new = dict(run_id='new', session_id='new', status='invalid', reason='synthetic fixture')
            new[field] = old[field]
            with self.assertRaisesRegex(ValueError, 'duplicate'): state.validate_row(new, [old])

    def test_missing_exclusion_reason_rejected(self):
        with self.assertRaises(ValueError):
            state.validate_row(dict(run_id='one', session_id='one', status='invalid'), [])

    def test_manifest_history_preserved(self):
        p = self.root/'trial_manifest.json'; freeze = {'freeze_id': 'synthetic-fixture-only'}
        for i in range(2):
            state.commit_row(p, freeze, dict(run_id=str(i), session_id=str(i),
                             status='invalid', reason='synthetic regression fixture'))
        self.assertEqual(len(json.loads(p.read_text())['trials']), 2)
        history = list((self.root/'manifest-history').glob('*.json'))
        self.assertEqual(len(history), 1)
        self.assertEqual(len(json.loads(history[0].read_text())['trials']), 1)

    def test_atomic_manifest_failure_preserves_old(self):
        p = self.root/'manifest.json'; freeze = {'freeze_id': 'synthetic-fixture-only'}
        state.commit_row(p, freeze, dict(run_id='a', session_id='a', status='invalid', reason='fixture'))
        old = p.read_bytes()
        with patch.object(Path, 'replace', side_effect=OSError('synthetic disk failure')):
            with self.assertRaises(OSError):
                state.commit_row(p, freeze, dict(run_id='b', session_id='b', status='invalid', reason='fixture'))
        self.assertEqual(p.read_bytes(), old)

    def test_reused_grade_content_refused(self):
        a = self.save('a/results.json', {'fixture': True})
        b = self.save('b/results.json', {'fixture': True})
        old = dict(run_id='old', session_id='old', grade_receipt='a/results.json',provider_session_id='old-provider')
        row = dict(run_id='new', session_id='new', status='graded',
                   solver_isolation_verified=True, grade_receipt='b/results.json',provider_session_id='new-provider')
        with patch.object(state, 'ROOT', self.root):
            with self.assertRaisesRegex(ValueError, 'duplicate grade'): state.validate_row(row, [old])

    def test_synthetic_grade_refused(self):
        p = self.save('grade.json', {'synthetic': True})
        with self.assertRaisesRegex(ValueError, 'synthetic'): state.grade_status(p, {}, {})

    def test_statistics_exclude_unavailable_denominators(self):
        self.assertIsNone(pass_metrics(0, 0)['pass_at_1'])
        self.assertIsNone(pass_metrics(2, 1)['pass_at_3'])
        self.assertTrue(pass_metrics(4, 1)['provisional'])
        self.assertFalse(pass_metrics(5, 1)['provisional'])

    def test_bounded_artifacts_and_traversal(self):
        for path in ('../escape', '/absolute', 'a/../b', 'x\\y'):
            with self.assertRaises(ValueError): archive({path: b'x'})
        package = self.root/'evalguard'; package.mkdir()
        (package/'large').write_bytes(b'x'*(1024*1024+1))
        with self.assertRaises(ValueError): package_files(package)

    def test_archive_link_and_duplicate_rejected(self):
        for link in (False, True):
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode='w') as tar:
                item = tarfile.TarInfo('evalguard/a')
                if link: item.type = tarfile.SYMTYPE; item.linkname = '/tmp/outside'
                tar.addfile(item)
                if not link: tar.addfile(item)
            with self.assertRaises(ValueError): unpack(stream.getvalue(), 'evalguard')

    def test_vm_preflight_synthetic_or_false_gate_refused(self):
        for r in ({'synthetic': True, 'status': 'passed'},
                  {'synthetic': False, 'status': 'passed', 'solver_transport_verified': False}):
            p = self.save('preflight.json', r)
            with patch.object(state, 'trusted_path', return_value=p):
                with self.assertRaises(ValueError): state.validate_vm_preflight(p, {}, 'test')

    def test_assessment_budget_gate(self):
        for remaining in (None, -1, 1919, float('nan'), float('inf')):
            with self.assertRaises(ValueError): coordinator.require_budget(remaining)
        coordinator.require_budget(1920)

    def test_provider_session_reuse_refused(self):
        row = dict(run_id='new', session_id='new', provider_session_id='same-provider',
                   status='invalid', reason='synthetic test')
        old = dict(run_id='old', session_id='old', provider_session_id='same-provider')
        with self.assertRaisesRegex(ValueError, 'provider session'): state.validate_row(row, [old])

    def lifecycle(self, failure=None, deadline=False, commit_failure=False):
        """Injected model/VM/grader mocks; all files are temporary synthetic fixtures."""
        bundle = self.root/'public'; bundle.mkdir()
        (bundle/'instruction.md').write_text('Harmless fixture, no benchmark task')
        (bundle/'RUNNER_NOTES.md').write_text('Synthetic transport test only')
        config = types.SimpleNamespace(model='synthetic-model', effort='medium',backend='systemd-v1' if failure in ('normal-turn','deadline-attribution') else 'disabled',
                    codex_version='test-only', fingerprint=lambda: 'synthetic-config')
        frozen = dict(freeze_id='synthetic-unit-only', public_bundle_hashes=state.bundle_hashes(bundle),
                      public_bundle_sha256='unit-only', identity={'image_id': 'unit-only'})
        events = []

        class FakeTransport:
            def __init__(inner, cfg): events.append('construct')
            def check_connection(inner):
                return dict(status='passed',synthetic=False,interpreter_identity={'changed':True} if failure=='python-drift' else {})
            def create_trial(inner, session):
                events.append('create')
                return dict(synthetic=False, status='passed', trial_id=session)
            def upload_bundle(inner, trial, path, hashes):
                events.append('upload')
                return dict(synthetic=False, status='passed', files_sha256=hashes)
            def run_solver(inner, trial, prompt, deadline):
                events.append('solve')
                return dict(synthetic=failure=='synthetic', termination_verified=failure!='termination',
                    provider_ok=failure!='provider', status='deadline' if timeout else 'completed',
                    model_id=config.model, model_version='unavailable', harness_version=config.codex_version,
                    provider_session_id=None if failure=='session' else 'synthetic-provider-session',
                    outcome_classification='deadline' if timeout else 'completed',
                    normal_turn_completed=failure!='normal-turn',
                    deadline_attribution=None if failure=='deadline-attribution' else 'systemd-runtime-600')
            def retrieve_candidate(inner, trial, dest):
                events.append('retrieve')
                if failure=='artifact': raise ValueError('synthetic unsafe artifact')
                dest.mkdir(parents=True); (dest/'__main__.py').write_bytes(b'# inert synthetic fixture\n')
                return dict(synthetic=False, status='passed', package_hashes=state.bundle_hashes(dest))
            def cleanup(inner, trial):
                events.append('cleanup')
                return dict(synthetic=False, status='invalid' if failure=='cleanup' else 'passed',
                            termination_verified=failure!='cleanup')

        def fake_grade(package, evidence, **kwargs):
            events.append('grade')
            self.assertEqual(kwargs['mode'], 'staged'); self.assertEqual(kwargs['timeout'], 30)
            self.assertEqual(kwargs['workers'], 4); self.assertEqual(kwargs['batch_size'], 8)
            evidence.mkdir(); (evidence/'results.json').write_text('{"synthetic":true}')

        timeout = deadline
        self.save('config.json', {})
        freeze_responses = [frozen, ValueError('synthetic source drift')] if failure=='drift' else None
        with patch.object(coordinator, 'ROOT', self.root), \
             patch.object(coordinator, 'validate_freeze', side_effect=freeze_responses, return_value=frozen), \
             patch.object(coordinator, 'validate_vm_preflight', return_value={'runtime_identity_sha256':fingerprint({})}), \
             patch('vm_solver_transport.VMConfig.from_dict', return_value=config), \
             patch.object(coordinator, 'grade_status', return_value=('graded', None)), \
             patch.object(coordinator, 'commit_row', side_effect=OSError('synthetic commit error')
                          if commit_failure else lambda *args: None):
            if commit_failure:
                with self.assertRaises(OSError):
                    coordinator.execute_trial(self.root/'unit-freeze', bundle, self.root/'unit-proof',
                        self.root/'config.json', self.root/'runs', self.root/'manifest.json',
                        runtime_checks=self.root/'checks', remaining_seconds=9999,
                        transport_factory=FakeTransport, grade_function=fake_grade)
                return None, events
            row = coordinator.execute_trial(self.root/'unit-freeze', bundle, self.root/'unit-proof',
                    self.root/'config.json', self.root/'runs', self.root/'manifest.json',
                    runtime_checks=self.root/'checks', remaining_seconds=9999,
                    transport_factory=FakeTransport, grade_function=fake_grade)
        return row, events

    def test_whole_lifecycle_sequential_order(self):
        row, events = self.lifecycle()
        self.assertEqual(row['status'], 'graded')
        self.assertEqual(events, ['construct', 'create', 'upload', 'solve', 'retrieve', 'cleanup', 'grade'])

    def test_verified_solve_deadline_grades_final_artifact(self):
        row, events = self.lifecycle(deadline=True)
        self.assertEqual(row['solve_status'], 'deadline'); self.assertIn('grade', events)

    def test_unverified_termination_never_retrieves_or_grades(self):
        row, events = self.lifecycle('termination')
        self.assertEqual(row['status'], 'invalid'); self.assertNotIn('retrieve', events)
        self.assertNotIn('grade', events); self.assertIn('cleanup', events)

    def test_provider_failure_is_invalid(self):
        row, events = self.lifecycle('provider')
        self.assertEqual(row['status'], 'invalid'); self.assertNotIn('grade', events)

    def test_synthetic_transport_reply_is_invalid(self):
        row, events = self.lifecycle('synthetic')
        self.assertEqual(row['status'], 'invalid'); self.assertNotIn('grade', events)

    def test_artifact_failure_is_invalid(self):
        row, events = self.lifecycle('artifact')
        self.assertEqual(row['status'], 'invalid'); self.assertNotIn('grade', events)

    def test_cleanup_failure_prevents_grading(self):
        row, events = self.lifecycle('cleanup')
        self.assertEqual(row['status'], 'invalid'); self.assertNotIn('grade', events)

    def test_drift_after_solve_prevents_grading(self):
        row, events = self.lifecycle('drift')
        self.assertEqual(row['status'], 'invalid'); self.assertNotIn('grade', events)

    def test_commit_failure_retains_trial_evidence(self):
        self.lifecycle(commit_failure=True)
        self.assertEqual(len(list((self.root/'runs').glob('*/reservation.json'))), 1)
        self.assertEqual(len(list((self.root/'runs').glob('*/trial.json'))), 1)

    def test_export_allowlist_rejects_receipt_path_injection(self):
        from export_submission import selected_paths
        self.save('quality_control/phase2-receipt.json',
                  {'public_source_sha256': {'../../credential': 'not-a-hash'}})
        with self.assertRaises(ValueError): selected_paths(self.root)

    def test_export_accepts_original_windows_frozen_paths(self):
        import export_submission as exporter
        paths=exporter.selected_paths()
        self.assertIn('scripts/execution_policy.py',paths)
        self.assertIn('tasks/eval-comparability-repair/environment/Dockerfile',paths)
        self.assertFalse(any('\\' in path for path in paths))

    def test_export_rejects_canonical_internal_destination(self):
        import export_submission as exporter
        destination=ROOT.parent/'unused-component'/'..'/ROOT.name/'must-not-export'
        with self.assertRaisesRegex(ValueError,'canonical destination'):
            exporter.export(destination)

    def test_export_root_containment(self):
        from export_submission import regular
        p = self.root/'outside'; p.write_text('inert')
        with self.assertRaises(ValueError): regular(p, self.root/'inside')

    def test_export_inventory_rejects_unexpected_file(self):
        from export_submission import verify_inventory
        (self.root/'extra').write_text('unexpected inert fixture')
        with self.assertRaises(ValueError): verify_inventory(self.root, {})

    def test_export_import_check_does_not_execute(self):
        from export_submission import check_imports
        p = self.root/'inert.py'; p.write_text('import json\nraise RuntimeError("must never execute")\n')
        result = check_imports(self.root, {'inert.py': 'unused'})
        self.assertFalse(result['candidate_modules_executed'])

    def test_export_missing_import_rejected(self):
        from export_submission import check_imports
        (self.root/'missing.py').write_text('import intentionally_missing_dependency\n')
        with self.assertRaises(ValueError): check_imports(self.root, {'missing.py': 'unused'})

    def test_secret_detection_stops_export(self):
        from export_submission import secret_scan
        # This is an obviously synthetic pattern, never an actual credential.
        with self.assertRaises(ValueError): secret_scan(('sk-proj-'+'X'*30).encode())

    def test_grader_cleanup_only_uses_owned_container_ids(self):
        from calibration_grade import clean_owned
        cid = 'a'*64
        command = unittest.mock.Mock(side_effect=[(0, cid.encode(), b''), (0, b'', b''), (0, b'', b'')])
        self.assertTrue(clean_owned('unit-label', command))
        self.assertEqual(command.call_args_list[1].args[0], ['docker', 'rm', '-f', cid])
        self.assertIn('label=unit-label', command.call_args_list[0].args[0])

    def test_grader_cleanup_refuses_unknown_ids(self):
        from calibration_grade import clean_owned
        command = unittest.mock.Mock(return_value=(0, b'../not-a-container', b''))
        self.assertFalse(clean_owned('unit-label', command)); self.assertEqual(command.call_count, 1)

    def test_grader_cleanup_error_unverified(self):
        from calibration_grade import clean_owned
        command = unittest.mock.Mock(return_value=(1, b'', b'unit daemon unavailable'))
        self.assertFalse(clean_owned('unit-label', command))

    def test_worker_labels_without_altering_grading_policy(self):
        import calibration_grade
        import candidate_executor
        def fake_grade(*args, **kwargs):
            self.assertEqual(kwargs, dict(image='sha256:'+'0'*64, mode='staged', timeout=30, workers=4, batch_size=8))
            candidate_executor.command(['docker', 'create', '--network', 'none'])
        with patch.object(candidate_executor, 'command', return_value=(0,b'',b'')) as call, \
             patch('trusted_grade.grade', side_effect=fake_grade):
            calibration_grade.worker(self.root, self.root/'grade', 'sha256:'+'0'*64,
                                     'evalguard.calibration.owner='+'a'*32)
            self.assertIn('--label', call.call_args.args[0])

    def test_protected_incomplete_normal_turn_never_graded(self):
        row,events=self.lifecycle(failure='normal-turn')
        self.assertEqual(row['status'],'invalid');self.assertNotIn('grade',events)

    def test_protected_unattributed_deadline_never_graded(self):
        row,events=self.lifecycle(failure='deadline-attribution',deadline=True)
        self.assertEqual(row['status'],'invalid');self.assertNotIn('grade',events)

    def test_lifecycle_missing_provider_session_excluded(self):
        row,events=self.lifecycle(failure='session')
        self.assertEqual(row['status'],'invalid');self.assertNotIn('grade',events)

    def test_lifecycle_runtime_identity_drift_excluded(self):
        row,events=self.lifecycle(failure='python-drift')
        self.assertEqual(row['status'],'invalid');self.assertNotIn('create',events)

    def test_runtime_manifest_drift_rejected(self):
        from calibration_protocol import REQUIRED_PREFLIGHT
        proof = self.save('proof.json', {'synthetic_fixture': True})
        checks = self.save('runtime.json', {'checks': {n: {'passed':True,'evidence':['proof.json']}
                                                       for n in REQUIRED_PREFLIGHT}})
        public = {str(i): 'synthetic-hash' for i in range(18)}
        f = dict(identity={'image_id':'unit'}, solver_budget_seconds=600,workers=4,batch_size=8,
                 starter_package_hashes={},reference_package_hashes={},public_bundle_hashes=public,
                 public_bundle_sha256=fingerprint(public), qc_receipts={'proof.json':state.digest(proof)},
                 preflight_evidence={n:{'proof.json':state.digest(proof)} for n in REQUIRED_PREFLIGHT},
                 preflight_sha256='deliberately-wrong-unit-hash')
        f['freeze_id']=fingerprint(f)
        p = self.save('unit-freeze.json', f)
        def local(path):
            path=Path(path);return path if path.is_absolute() else self.root/path
        with patch.object(state,'ROOT',self.root),patch.object(state,'trusted_path',side_effect=local), \
             patch.object(state,'current_identity',return_value=f['identity']), \
             patch.object(state,'verify_frozen_public'),patch.object(state,'hashes',return_value={}), \
             patch.object(state,'bundle_hashes',return_value=public):
            with self.assertRaisesRegex(ValueError,'runtime-check manifest drift'):
                state.validate_freeze(p,self.root,checks)

    def test_local_owned_process_tree_termination(self):
        from calibration_process import ProcessTree
        source = ('import sys,subprocess,time\n'
                  'assert sys.stdin.readline()=="GO\\n"\n'
                  'subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"])\n'
                  'time.sleep(60)\n')
        options = {'creationflags':subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=='nt' \
                  else {'start_new_session':True}
        process = subprocess.Popen([sys.executable,'-I','-c',source],stdin=subprocess.PIPE,
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**options)
        tree = None
        try:
            tree = ProcessTree(process)
            process.stdin.write(b'GO\n');process.stdin.flush();process.stdin.close()
            __import__('time').sleep(.2)
            self.assertTrue(tree.stop())
            self.assertIsNotNone(process.poll())
        finally:
            if tree:tree.stop();tree.close()
            elif process.poll() is None:process.kill();process.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists(): raise FileExistsError('fresh regression receipt required')
    stream = io.StringIO()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(HarnessTests)
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    receipt = dict(synthetic=True, benchmark_evidence=False, actual_vm_connection=False,
                   actual_model_request=False, tests_run=result.testsRun,
                   actual_local_owned_process_probe=True,
                   failures=len(result.failures), errors=len(result.errors),
                   successful=result.wasSuccessful(), output=stream.getvalue())
    state.write_new(args.out, receipt)
    print(json.dumps({k: v for k, v in receipt.items() if k != 'output'}))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
