"""Offline transport regression checks: no SSH, guest, provider or credentials read."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from vm_solver_transport import VMConfig, Transport
from vm_preflight import preflight
import vm_guest


class Checks(unittest.TestCase):
    def test_known_provider_observation_superset(self):
        from vm_preflight import valid_probe
        base=dict(status='passed',passed=True,synthetic=False,termination_verified=True,
                  model_id=self.cfg.model,harness_version=self.cfg.codex_version)
        facts=dict(authenticated_request_completed=True,harmless_task_only=True,provider_request_completed=True)
        for name in ('benign_provider','provider_transport'):
            self.assertTrue(valid_probe(dict(base,probe=name,observations=facts),name,self.cfg))
            self.assertFalse(valid_probe(dict(base,probe=name,observations=dict(facts,unknown=True)),name,self.cfg))
            self.assertFalse(valid_probe(dict(base,probe=name,observations=dict(facts,provider_request_completed=1)),name,self.cfg))
            self.assertFalse(valid_probe(dict(base,probe=name,observations={}),name,self.cfg))
    def test_protected_public_archive_has_regular_entries_only(self):
        import io,tarfile,hashlib,base64,importlib.util
        from vm_solver_transport import service_archive
        files={f'evalguard/module{i}.py':b'# harmless public-protocol fixture\n' for i in range(18)}
        raw=service_archive(files)
        with tarfile.open(fileobj=io.BytesIO(raw)) as stream:
            self.assertEqual(len(stream.getmembers()),18)
            self.assertTrue(all(row.isreg() for row in stream.getmembers()))
        spec=importlib.util.spec_from_file_location('protected_policy_test',Path(__file__).with_name('guest_runtime')/'policy.py')
        policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
        expected={n:hashlib.sha256(b).hexdigest() for n,b in files.items()}
        self.assertEqual(policy.unpack(base64.b64encode(raw),expected),files)

    def test_protected_archive_still_rejects_traversal(self):
        from vm_solver_transport import service_archive
        with self.assertRaises(ValueError):service_archive({'../escape':b'fixture'})
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name); (p/'key').touch();(p/'hosts').touch()
        self.data=dict(host='vm.example',user='solver',identity_file=str(p/'key'),
                       known_hosts=str(p/'hosts'),guest_root='/home/solver/trials',model='test-model',python='/opt/test/python3.12')
        self.cfg=VMConfig.from_dict(self.data)

    def test_config_rejects_root_traversal_and_shell(self):
        for changes in ({'user':'root'},{'host':'x;whoami'},{'guest_root':'/home/solver/../private'},
                        {'guest_root':'/tmp/trials'},{'port':True}):
            with self.assertRaises(ValueError): VMConfig.from_dict(dict(self.data,**changes))

    def test_fingerprint_stable(self):
        self.assertEqual(self.cfg.fingerprint(),VMConfig.from_dict(dict(reversed(list(self.data.items())))).fingerprint())

    def test_ssh_policy_no_inherited_config(self):
        with patch('vm_solver_transport.command',return_value=(0,b'{"status":"passed","synthetic":false}',b'')) as call:
            result=Transport(self.cfg).check_connection()
        argv=call.call_args.args[0]
        for opt in ('StrictHostKeyChecking=yes','IdentitiesOnly=yes','ForwardAgent=no','ClearAllForwardings=yes'):
            self.assertIn(opt,argv)
        self.assertEqual(argv[1:3],['-F','none']);self.assertFalse(result['synthetic'])

    def test_ssh_failure_never_proves_kill(self):
        with patch('vm_solver_transport.command',side_effect=RuntimeError('timeout')):
            result=Transport(self.cfg).run_solver({'trial_id':'fresh'},'harmless')
        self.assertFalse(result['termination_verified']);self.assertEqual(result['status'],'invalid')

    def test_no_vm_preflight_cannot_pass(self):
        class Fake:
            def check_connection(self): return dict(status='invalid')
        result=preflight(self.cfg,Fake())
        self.assertFalse(result['solver_isolation_verified']);self.assertEqual(result['status'],'blocked')
        self.assertTrue(result['synthetic'])

    def test_upload_inventory_rejected_before_ssh(self):
        p=Path(self.tmp.name)/'bundle';p.mkdir();(p/'only').write_text('one')
        with patch('vm_solver_transport.command') as call:
            with self.assertRaises(ValueError): Transport(self.cfg).upload_bundle({'trial_id':'fresh'},p,{})
            call.assert_not_called()

    def test_traversal_session(self):
        with self.assertRaises(ValueError): vm_guest.scoped('/home/solver/trials','../oops')


    def test_remote_synthetic_and_missing_labels_rejected(self):
        for response in ({'status':'passed','synthetic':True},{'status':'passed'}):
            with patch('vm_solver_transport.command',return_value=(0,json.dumps(response).encode(),b'')):
                result=Transport(self.cfg).check_connection()
            self.assertEqual(result['status'],'invalid')
            self.assertFalse(result['termination_verified'])

    def test_fingerprint_binds_hostkeys(self):
        before=self.cfg.fingerprint()
        Path(self.cfg.known_hosts).write_text('changed public host key')
        self.assertNotEqual(before,self.cfg.fingerprint())

    def test_extra_security_probes_required(self):
        from vm_preflight import REQUIRED
        for name in ('outside_write_denied','deadline_cleanup_recovery'):
            self.assertIn(name,REQUIRED);self.assertIn(name,vm_guest.PROBES)

    def test_candidate_oversize_rejected(self):
        root=Path(self.tmp.name)/'candidate';root.mkdir()
        (root/'large').write_bytes(b'x'*(1024*1024+1))
        with self.assertRaises(ValueError): vm_guest.files(root)

    def test_candidate_symlink_rejected(self):
        root=Path(self.tmp.name)/'candidate';root.mkdir()
        try: (root/'link').symlink_to(Path(self.tmp.name)/'key')
        except OSError: self.skipTest('symlink privilege unavailable')
        with self.assertRaises(ValueError): vm_guest.files(root)

    def test_bad_artifact_proof_not_collected(self):
        class Fake:
            collected=False
            def check_connection(self): return dict(status='passed',os='linux',uid=1000,synthetic=False)
            def create_trial(self,*a): return dict(status='passed',trial_id='fresh',synthetic=False)
            def upload_bundle(self,*a): return dict(status='passed',synthetic=False)
            def probe(self,trial,name):
                return dict(status='passed',passed=True,synthetic=False,termination_verified=name!='artifact_retrieval',
                            model_id='test-model',harness_version='0.177.4',provider_ok=True,provider_session_id='fresh')
            def retrieve_candidate(self,*a): self.collected=True;return dict(status='passed')
            def cleanup(self,*a): return dict(status='passed',termination_verified=True,cleanup_verified=True)
        fake=Fake();result=preflight(self.cfg,fake,Path(self.tmp.name),{})
        self.assertFalse(fake.collected);self.assertFalse(result['solver_isolation_verified']);self.assertTrue(result['synthetic'])

    def test_upload_failure_stops_dependent_probes(self):
        class Fake:
            probed=False;cleaned=False
            def check_connection(self): return dict(status='passed',os='linux',uid=1000,
                synthetic=False,harness_version='0.177.4')
            def create_trial(self,*a): return dict(status='passed',trial_id='fresh',synthetic=False)
            def upload_bundle(self,*a): return dict(status='invalid',synthetic=False)
            def probe(self,*a): self.probed=True;raise AssertionError('must stop after failed transfer')
            def cleanup(self,*a):
                self.cleaned=True
                return dict(status='passed',synthetic=False,termination_verified=True,cleanup_verified=True)
        fake=Fake();r=preflight(self.cfg,fake,Path(self.tmp.name),{str(i):str(i) for i in range(18)})
        self.assertFalse(fake.probed);self.assertTrue(fake.cleaned);self.assertEqual(r['status'],'blocked')

    def test_cleanup_exception_preserves_blocked_receipt(self):
        class Fake:
            def check_connection(self): return dict(status='passed',os='linux',uid=1000,
                synthetic=False,harness_version='0.177.4')
            def create_trial(self,*a): return dict(status='passed',trial_id='fresh',synthetic=False)
            def upload_bundle(self,*a): raise ValueError('synthetic-sensitive-value-not-to-copy')
            def cleanup(self,*a): raise RuntimeError('synthetic-sensitive-value-not-to-copy')
        r=preflight(self.cfg,Fake(),Path(self.tmp.name),{str(i):str(i) for i in range(18)})
        self.assertFalse(r['checks']['cleanup']['passed']);self.assertEqual(r['status'],'blocked')
        self.assertNotIn('synthetic-sensitive-value-not-to-copy',json.dumps(r))

    def test_measured_observations_required(self):
        from vm_preflight import valid_probe
        base=dict(status='passed',passed=True,synthetic=False,termination_verified=True,
                  probe='outside_write_denied',model_id=self.cfg.model,harness_version=self.cfg.codex_version)
        self.assertFalse(valid_probe(base,'outside_write_denied',self.cfg))
        self.assertTrue(valid_probe(dict(base,observations={'outside_canary_write_denied':True}),
                                    'outside_write_denied',self.cfg))
        self.assertFalse(valid_probe(dict(base,observations={'outside_canary_write_denied':1}),
                                     'outside_write_denied',self.cfg))

    def test_all_mocked_probes_never_actual_vm_proof(self):
        from vm_guest import PROBE_OBSERVATIONS
        expected={str(i):str(i) for i in range(18)}
        class Fake:
            def check_connection(inner): return dict(status='passed',os='linux',uid=1000,
                synthetic=False,harness_version=self.cfg.codex_version)
            def create_trial(inner,session): return dict(status='passed',trial_id=session,synthetic=False)
            def upload_bundle(inner,*a): return dict(status='passed',synthetic=False,files_sha256=expected)
            def probe(inner,trial,name,**kwargs): return dict(status='passed',passed=True,synthetic=False,
                termination_verified=True,probe=name,provider_ok=True,provider_session_id='synthetic-'+trial['trial_id'],
                model_id=self.cfg.model,harness_version=self.cfg.codex_version,
                observations={k:True for k in PROBE_OBSERVATIONS[name]})
            def retrieve_candidate(inner,*a): return dict(status='passed',synthetic=False,
                termination_verified=True,package_hashes={'inert':'synthetic-hash'})
            def cleanup(inner,*a): return dict(status='passed',synthetic=False,
                termination_verified=True,cleanup_verified=True)
        result=preflight(self.cfg,Fake(),Path(self.tmp.name),expected)
        self.assertTrue(all(c['passed'] for c in result['checks'].values()))
        self.assertTrue(result['synthetic']);self.assertFalse(result['solver_transport_verified'])
        self.assertFalse(result['solver_isolation_verified'])


if __name__=='__main__': unittest.main()
