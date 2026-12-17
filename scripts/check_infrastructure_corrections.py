"""Synthetic infrastructure regressions; no SSH, model, or actual freeze authorization."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from evidence_paths import evidence_key, serialized_path, evidence_links
import calibration_protocol as protocol
import calibration_state as state
import vm_guest as guest
from vm_solver_transport import VMConfig, Transport
import check_actual_vm_readiness as readiness


class Checks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root/'sub'/'proof.json'
        self.file.parent.mkdir()
        self.file.write_text('{}')
        (self.root/'key').touch(); (self.root/'hosts').touch()
        self.data = dict(host='vm.example',user='solver',identity_file=str(self.root/'key'),
                         known_hosts=str(self.root/'hosts'),guest_root='/home/solver/trials',
                         model='synthetic-model',python='/opt/approved/python3.12')
        self.cfg=VMConfig.from_dict(self.data)
        mocked_home=patch.object(guest.Path,'home',return_value=self.root)
        mocked_home.start();self.addCleanup(mocked_home.stop)

    def test_native_windows_conversion(self):
        if os.name != 'nt': self.skipTest('requires actual Windows native filesystem')
        self.assertEqual(evidence_key(str(self.file),self.root),'sub/proof.json')

    def test_posix_conversion(self):
        self.assertEqual(evidence_key('sub/proof.json',self.root),'sub/proof.json')

    def test_producer_consumer_roundtrip(self):
        key=evidence_key(self.file,self.root)
        self.assertEqual(serialized_path(key,self.root),self.file)

    def test_absolute_serialized_rejected(self):
        with self.assertRaises(ValueError): serialized_path(str(self.file),self.root)

    def test_drive_serialized_rejected(self):
        for key in ('C:/proof.json','C:proof.json','sub\\proof.json'):
            with self.assertRaises(ValueError): serialized_path(key,self.root)

    def test_traversal_noncanonical_rejected(self):
        for key in ('sub/../sub/proof.json','sub//proof.json','./sub/proof.json','/sub/proof.json'):
            with self.assertRaises(ValueError): serialized_path(key,self.root)

    def test_outside_root_rejected(self):
        with self.assertRaises(ValueError): evidence_key(Path(__file__).resolve(),self.root)

    def test_duplicate_normalized_identity_rejected(self):
        with self.assertRaises(ValueError): evidence_links([self.file,'sub/proof.json'],self.root)

    def test_modified_evidence_detected(self):
        before=evidence_links([self.file],self.root)
        self.file.write_text('{"changed":true}')
        self.assertNotEqual(before,evidence_links([self.file],self.root))

    def test_fingerprint_tamper_still_rejected(self):
        self.file.write_text(json.dumps(dict(freeze_id='bad')))
        with patch.object(state,'trusted_path',return_value=self.file):
            with self.assertRaisesRegex(ValueError,'fingerprint'): state.validate_freeze(self.file,self.root)

    def test_synthetic_freeze_no_authorization(self):
        self.file.write_text(json.dumps(dict(synthetic=True)))
        with patch.object(state,'trusted_path',return_value=self.file):
            with self.assertRaisesRegex(ValueError,'synthetic'): state.validate_freeze(self.file,self.root)

    def test_vm_evidence_lookup(self):
        from vm_preflight import REQUIRED
        row=dict(status='passed',synthetic=False,solver_transport_verified=True,
                 solver_isolation_verified=True,config_sha256='synthetic',
                 checks={name:dict(passed=True) for name in REQUIRED})
        self.file.write_text(json.dumps(row))
        links=evidence_links([self.file],self.root)
        freeze={'preflight_evidence':dict(solver_transport=links,solver_isolation=links)}
        with patch.object(state,'ROOT',self.root),patch.object(state,'trusted_path',return_value=self.file):
            self.assertEqual(state.validate_vm_preflight(self.file,freeze,'synthetic'),row)

    def test_complete_validator_canonical_evidence_loops(self):
        # In-memory payload under mocked actual-dependent checks, never authorization.
        proof_hash=protocol.digest(self.file)
        runtime=self.root/'runtime.json'
        checks={'checks':{n:dict(passed=True,evidence=[str(self.file)]) for n in protocol.REQUIRED_PREFLIGHT}}
        runtime.write_text(json.dumps(checks))
        public={str(i):'synthetic-hash' for i in range(18)}
        f=dict(identity={'image_id':'synthetic'},starter_package_hashes={},reference_package_hashes={},
               solver_budget_seconds=600,workers=4,batch_size=8,public_bundle_hashes=public,
               public_bundle_sha256=protocol.fingerprint(public),qc_receipts={'sub/proof.json':proof_hash},
               preflight_evidence={n:{'sub/proof.json':proof_hash} for n in protocol.REQUIRED_PREFLIGHT},
               preflight_sha256=protocol.digest(runtime))
        f['freeze_id']=protocol.fingerprint(f)
        stored=self.root/'SYNTHETIC-validator-fixture.json';stored.write_text('{"synthetic":true}')
        actual_load=state.load
        with patch.object(state,'ROOT',self.root),patch.object(state,'trusted_path',side_effect=lambda p:Path(p)), \
             patch.object(state,'load',side_effect=lambda p:f if Path(p)==stored else actual_load(p)), \
             patch.object(state,'current_identity',return_value=f['identity']),patch.object(state,'verify_frozen_public'), \
             patch.object(state,'hashes',return_value={}),patch.object(state,'bundle_hashes',return_value=public):
            self.assertEqual(state.validate_freeze(stored,self.root,runtime),f)
            self.file.write_text('{"modified":true}')
            with self.assertRaisesRegex(ValueError,'evidence drift'):state.validate_freeze(stored,self.root,runtime)
        self.assertEqual(json.loads(stored.read_text()),{'synthetic':True})

    def test_fresh_synthetic_freeze_generation_roundtrip(self):
        # Real producer exercised, actual-dependent collaborators mocked. Never an actual freeze.
        import contextlib
        payload={'instruction.md':'synthetic'}
        for name in ('baseline1','baseline2','oracle1','oracle2','apply1','apply2'):
            (self.root/name).write_text(json.dumps(dict(solution_hashes={},solve_exit=0,
                stale_package_file_removed=True,image_id='synthetic-image',package_hashes={})))
        preflight=self.root/'runtime.json'
        preflight.write_text(json.dumps({'checks':{n:dict(passed=True,evidence=[str(self.file)])
                                                  for n in protocol.REQUIRED_PREFLIGHT}}))
        with tempfile.TemporaryDirectory() as tmp:
            bundle=Path(tmp)/'bundle';bundle.mkdir();(bundle/'instruction.md').write_text('synthetic')
            expected={'instruction.md':hashlib.sha256(b'synthetic').hexdigest()}
            out=self.root/'SYNTHETIC-freeze-fixture.json'
            verdict=dict(cases=[dict(case_id='V01-public',passed=False),dict(case_id='V02-public',passed=True)])
            with contextlib.ExitStack() as stack:
                for name,value in dict(ROOT=self.root,TASK=self.root).items():stack.enter_context(patch.object(protocol,name,value))
                stack.enter_context(patch.object(protocol,'current_identity',return_value={}))
                stack.enter_context(patch.object(protocol,'hashes',return_value={}))
                stack.enter_context(patch.object(protocol,'solution_hashes',return_value={}))
                stack.enter_context(patch.object(protocol,'distinct_receipts',return_value=[self.file]))
                stack.enter_context(patch.object(protocol,'verify_grade',return_value=verdict))
                stack.enter_context(patch.object(protocol,'export',return_value={'files_sha256':expected}))
                (self.root/'solution').mkdir();(self.root/'solution/solve.sh').touch()
                f=protocol.create_freeze('synthetic-image',['baseline1','baseline2'],['oracle1','oracle2'],
                                         ['apply1','apply2'],bundle,preflight,out)
                self.assertEqual(f['preflight_evidence']['solver_transport'],evidence_links([self.file],self.root))
                self.assertEqual(f['freeze_id'],protocol.fingerprint({k:v for k,v in f.items() if k!='freeze_id'}))
                for key in f['qc_receipts']:self.assertTrue(serialized_path(key,self.root).is_file())
                # Label immediately before fixture is allowed out of the mocked producer context.
                f['synthetic']=True;out.write_text(json.dumps(f))
            with patch.object(state,'trusted_path',return_value=out):
                with self.assertRaisesRegex(ValueError,'synthetic'):state.validate_freeze(out,bundle)

    def test_explicit_python_required(self):
        raw=dict(self.data);raw.pop('python')
        with self.assertRaises(ValueError): VMConfig.from_dict(raw)

    def test_python_path_validation(self):
        for value in ('python3','/opt/../bin/python3'):
            with self.assertRaises(ValueError):VMConfig.from_dict(dict(self.data,python=value))

    def test_interpreter_guard_safe_message(self):
        with patch.object(guest.sys,'version_info',(3,10,12)):
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.cli_check({})
        self.assertEqual(guest.failure(caught.exception)['reason_code'],'python_incompatible')

    def test_cleanup_api_guard(self):
        with patch.object(guest.inspect,'signature',return_value=type('Signature',(),{'parameters':{}})()):
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.interpreter_identity({})
        self.assertEqual(guest.failure(caught.exception)['reason_code'],'cleanup_api_unsupported')

    def test_unknown_exception_never_leaks(self):
        self.assertNotIn('SENSITIVE_CANARY',json.dumps(guest.failure(ValueError('SENSITIVE_CANARY'))))

    def test_writable_interpreter_rejected(self):
        with patch.object(guest.os,'access',return_value=True), \
             patch.object(guest.shutil.rmtree,'avoids_symlink_attacks',True), \
             patch.object(guest.inspect,'signature',return_value=type('Signature',(),{'parameters':{'dir_fd':None}})()):
            with self.assertRaises(guest.RuntimeFailure) as caught:
                guest.interpreter_identity({'python':guest.sys.executable})
        self.assertEqual(caught.exception.reason_code,'python_untrusted')

    def test_cli_discovery_exit_classification(self):
        process=type('Process',(),dict(poll=lambda self:1,returncode=1,pid=123))()
        with patch.object(guest,'interpreter_identity',return_value={}),patch.object(guest.subprocess,'Popen',return_value=process):
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.cli_check({'codex':'/synthetic'})
        self.assertEqual(caught.exception.reason_code,'cli_discovery_failure')
        self.assertEqual(caught.exception.command_exit_code,1)

    def test_cli_per_command_deadline_terminates(self):
        process=type('Process',(),dict(poll=lambda self:None,pid=123))()
        with patch.object(guest,'interpreter_identity',return_value={}),patch.object(guest.subprocess,'Popen',return_value=process), \
             patch.object(guest.time,'monotonic',side_effect=[0,1,1,12]),patch.object(guest,'terminate',return_value=True) as stop:
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.cli_check({'codex':'/synthetic'})
        self.assertEqual(caught.exception.reason_code,'runtime_deadline');stop.assert_called_once()

    def test_cli_cumulative_deadline_stops_next_command(self):
        with patch.object(guest,'interpreter_identity',return_value={}), \
             patch.object(guest.time,'monotonic',side_effect=[0,26]),patch.object(guest.subprocess,'Popen') as launch:
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.cli_check({'codex':'/synthetic'})
        self.assertEqual(caught.exception.reason_code,'runtime_deadline');launch.assert_not_called()

    def test_missing_launcher_safe_diagnostic(self):
        with patch.object(guest,'cli_check',return_value={}):
            with self.assertRaises(guest.RuntimeFailure) as caught:
                guest.protected({'launcher':str(self.root/'absent')},self.root)
        self.assertEqual(caught.exception.reason_code,'launcher_missing')

    def test_unsupported_cli_flags(self):
        process=type('Process',(),dict(poll=lambda self:0,returncode=0,pid=123))()
        with patch.object(guest,'interpreter_identity',return_value={}),patch.object(guest.subprocess,'Popen',return_value=process):
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.cli_check({'codex':'/synthetic','codex_version':'0.177.4'})
        self.assertEqual(caught.exception.reason_code,'unsupported_cli')

    def test_forged_termination_cannot_cleanup(self):
        trial=self.root/'trial';trial.mkdir()
        (trial/'started.json').write_text('{}')
        (trial/'termination.json').write_text('{"termination_verified":true}')
        with patch.object(guest.os,'getuid',return_value=1000,create=True),patch.object(guest,'scoped',return_value=trial):
            with self.assertRaises(guest.RuntimeFailure) as caught:guest.run(dict(action='cleanup',root='unused',session='trial'))
        self.assertEqual(caught.exception.reason_code,'termination_unverified')
        self.assertTrue(trial.exists())

    def test_ssh_failure_structured(self):
        with patch('vm_solver_transport.command',return_value=(255,b'',b'SENSITIVE_CANARY')):
            result=Transport(self.cfg).check_connection()
        self.assertEqual(result['reason_code'],'ssh_connectivity_failure')
        self.assertEqual(result['command_exit_code'],255)
        self.assertNotIn('SENSITIVE_CANARY',json.dumps(result))

    def test_malformed_remote_json(self):
        with patch('vm_solver_transport.command',return_value=(0,b'not-json',b'')):
            self.assertEqual(Transport(self.cfg).check_connection()['reason_code'],'helper_protocol_invalid')

    def test_transport_deadlines_and_python_propagated(self):
        with patch('vm_solver_transport.command',return_value=(0,b'{"synthetic":false,"status":"passed"}',b'')) as call:
            Transport(self.cfg).check_connection()
            self.assertEqual(call.call_args.kwargs['timeout'],55)
            self.assertIn(self.cfg.python,call.call_args.args[0][-1])
            self.assertEqual(json.loads(call.call_args.kwargs['stdin'])['python'],self.cfg.python)
            Transport(self.cfg).run_solver({'trial_id':'test'},'harmless')
            self.assertEqual(call.call_args.kwargs['timeout'],750)
            Transport(self.cfg).probe({'trial_id':'test'},'sandbox')
            self.assertEqual(call.call_args.kwargs['timeout'],200)

    def test_runtime_only_never_auth_or_probe(self):
        with patch('vm_solver_transport.command',return_value=(0,b'{"synthetic":false,"status":"passed"}',b'')) as call:
            result=readiness.check(self.cfg,self.root/'readiness',True)
        self.assertEqual(call.call_count,1)
        self.assertFalse(result['provider_request_executed'])

    def test_solver_owned_termination_not_trusted(self):
        trial=self.root/'trial';(trial/'workspace').mkdir(parents=True)
        (trial/'termination.json').write_text('{"termination_verified":true}')
        with patch.object(guest.os,'getuid',return_value=1000,create=True),patch.object(guest,'scoped',return_value=trial):
            with self.assertRaises(guest.RuntimeFailure):guest.run(dict(action='retrieve',root='unused',session='trial'))

    def test_counted_row_requires_provider_identity(self):
        with self.assertRaisesRegex(ValueError,'provider session'):
            state.validate_row(dict(status='graded',run_id='a',session_id='b',solver_isolation_verified=True),[])

    def test_aggregate_provider_reuse_from_excluded_attempt_rejected(self):
        f=dict(identity={'image_id':'synthetic'},starter_package_hashes={},reference_package_hashes={})
        f['freeze_id']=protocol.fingerprint(f)
        metadata=dict(model_id='synthetic',model_version='unavailable',harness='synthetic',
                      harness_version='synthetic',reasoning_effort='low',solver_budget_seconds=600)
        rows=[dict(metadata,run_id='a',session_id='a',provider_session_id='reused',status='invalid',reason='fixture'),
              dict(metadata,run_id='b',session_id='b',provider_session_id='reused',status='graded')]
        with patch.object(protocol,'trusted_path',side_effect=lambda p:Path(p)), \
             patch.object(protocol,'load',side_effect=lambda p:f if str(p)=='f.json' else {'freeze_id':f['freeze_id'],'trials':rows}), \
             patch.object(protocol,'current_identity',return_value=f['identity']),patch.object(protocol,'verify_frozen_public'), \
             patch.object(protocol,'hashes',return_value={}):
            with self.assertRaisesRegex(ValueError,'duplicate provider'):protocol.aggregate('f.json','m.json')


if __name__=='__main__':unittest.main()
