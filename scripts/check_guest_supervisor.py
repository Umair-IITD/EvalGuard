"""Local synthetic supervisor tests. Linux file tests use harmless temporary data only."""
import base64
import io
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).with_name('guest_runtime')))
import policy
from provider_events import Events, classify
import systemd_control
import service
import server
import worker


class Protocol(unittest.TestCase):
    def test_provider_outcomes(self):
        normal=dict(provider_ok=True,provider_session_id='actual-harness-thread',provider_failed=False,
                    forbidden_tools=False,turn_completed=True,passed=True,exit_code=0)
        control=dict(termination_verified=True,cgroup_empty=True,systemd_result='success')
        self.assertEqual(classify(normal,control),'completed')
        for change in ({'turn_completed':False},{'exit_code':1},{'provider_failed':True},
                       {'provider_session_id':None},{'capture_limit':True}):
            self.assertEqual(classify(dict(normal,**change),control),'invalid')
        partial=dict(normal,turn_completed=False,passed=False,exit_code=-9)
        self.assertEqual(classify(partial,dict(control,systemd_result='timeout')),'deadline')
        self.assertEqual(classify(partial,dict(control,systemd_result='timeout'),50),'invalid')
        self.assertEqual(classify(partial,dict(control,external_deadline=True)),'invalid')
        self.assertEqual(classify(partial,dict(control,systemd_result='oom-kill')),'invalid')
        self.assertEqual(classify(dict(partial,provider_ok=False),dict(control,systemd_result='timeout')),'invalid')
        self.assertEqual(classify(normal,dict(control,termination_verified=False)),'invalid')

    def test_two_authenticated_harness_sessions_required(self):
        first=dict(provider_ok=True,normal_turn_completed=True,provider_session_id='harness-one')
        second=dict(provider_ok=True,turn_completed=True,passed=True,provider_session_id='harness-two')
        self.assertTrue(service.distinct_sessions(first,second))
        for update in ({'provider_session_id':'harness-one'},{'provider_session_id':None},
                       {'turn_completed':False},{'provider_ok':False}):
            self.assertFalse(service.distinct_sessions(first,dict(second,**update)))

    def test_provider_failure_events(self):
        e=Events()
        for row in ({'type':'thread.started','thread_id':'harness'},
                    {'type':'item.completed','item':{'type':'agent_message'}},
                    {'type':'turn.failed','error':{'message':'SYNTHETIC_SENSITIVE'}}):e.feed(json.dumps(row))
        self.assertTrue(e.receipt()['provider_failed'])
        self.assertNotIn('SYNTHETIC_SENSITIVE',json.dumps(e.receipt()))
    def test_only_fixed_operations(self):
        for row in ({'action':'exec','trial':'fresh'}, {'action':'run','trial':'fresh','command':'id'},
                    {'action':'create','trial':'../escape'},{'action':'status','trial':''}):
            with self.assertRaises(ValueError):policy.validate(row)

    def test_trial_syntax(self):
        for value in ('../x','x/y','x;id','/x','a'*65,None,True):
            with self.assertRaises(ValueError):policy.identifier(value)

    def test_fixed_probe_and_reset_identity(self):
        with self.assertRaises(ValueError):policy.validate(dict(action='probe',trial='one',probe='fresh_state',previous_trial='one'))
        self.assertEqual(policy.validate(dict(action='probe',trial='two',probe='fresh_state',previous_trial='one')),'probe')
        with self.assertRaises(ValueError):policy.validate(dict(action='probe',trial='two',probe='custom'))

    def test_duplicate_json_and_nonfinite(self):
        for raw in ('{"a":1,"a":2}','{"a":NaN}'):
            with self.assertRaises(ValueError):policy.strict_json(raw)

    def test_frames_bounded_and_truncated(self):
        class Fake:
            def __init__(self,data):self.data=data
            def recv(self,n):out=self.data[:n];self.data=self.data[n:];return out
        for value in (b'',struct.pack('!I',policy.MAX_FRAME+1),struct.pack('!I',10)+b'{}'):
            with self.assertRaises(ValueError):server.receive(Fake(value))
        self.assertEqual(server.receive(Fake(struct.pack('!I',2)+b'{}')), {})

    def test_artifact_paths(self):
        for value in ('../escape','/abs','x\\y','x//y','C:/drive','a/./b'):
            with self.assertRaises(ValueError):policy.relative(value)

    def test_public_archive_exactness_and_links(self):
        stream=io.BytesIO()
        with tarfile.open(fileobj=stream,mode='w') as tar:
            item=tarfile.TarInfo('link');item.type=tarfile.SYMTYPE;item.linkname='/outside';tar.addfile(item)
        with self.assertRaises(ValueError):policy.unpack(base64.b64encode(stream.getvalue()),{})
        with self.assertRaises(ValueError):policy.unpack('invalid-base64!',{})

    def test_permission_layout_preserves_auth_denial(self):
        cfg=policy.settings('/workspace','/state','/synthetic')
        fs=cfg['permissions.evalguard.filesystem']
        self.assertEqual(fs[policy.AUTH+'/auth.json'],'deny')
        self.assertEqual(fs[policy.AUTH+'/tmp/arg0-linux'],'read')
        self.assertNotIn(policy.AUTH,fs)  # Whole-parent deny breaks helper re-exec.
        self.assertFalse(cfg['permissions.evalguard.network']['enabled'])
        self.assertEqual(fs['/run/evalguard-supervisor'],'deny')
        self.assertNotIn('sandbox_mode',cfg)

    def test_thread_creation_alone_not_auth(self):
        e=Events();e.feed(b'{"type":"thread.started","thread_id":"synthetic-thread"}')
        self.assertFalse(e.receipt()['provider_ok'])

    def test_authenticated_partial_deadline_preserves_provenance(self):
        e=Events()
        for row in ({'type':'thread.started','thread_id':'synthetic'},
                    {'type':'item.completed','item':{'type':'command_execution','exit_code':0}}):e.feed(json.dumps(row))
        self.assertTrue(e.receipt()['provider_ok']);self.assertFalse(e.receipt()['turn_completed'])

    def test_forbidden_tool_and_duplicate_threads_invalidate(self):
        e=Events()
        for row in ({'type':'thread.started','thread_id':'synthetic'},
                    {'type':'item.completed','item':{'type':'agent_message'}},
                    {'type':'item.completed','item':{'type':'mcp_tool_call'}}):e.feed(json.dumps(row))
        self.assertFalse(e.receipt()['provider_ok'])
        e=Events();e.feed('{"type":"thread.started","thread_id":"a"}');e.feed('{"type":"thread.started","thread_id":"b"}')
        self.assertIsNone(e.receipt()['provider_session_id'])

    def test_systemd_fixed_authority(self):
        with patch.object(systemd_control,'command',return_value=(0,'')) as call:
            systemd_control.Units().start('egb2-test.service',Path('/fixed/job.json'),Path('/fixed/log'),600)
        argv=call.call_args.args[0]
        for value in ('--property=User=evalsolver','--property=Delegate=no','--property=KillMode=control-group',
                      '--property=RuntimeMaxSec=600','--property=BindPaths='+str(Path('/fixed/workspace'))+':/workspace'):
            self.assertIn(value,argv)
        self.assertFalse(any('ExitType=' in p for p in argv))
        with self.assertRaises(ValueError):systemd_control.Units().start('x',Path('/x'),Path('/x'),601)

    def test_missing_population_never_proves_termination(self):
        unit=systemd_control.Units()
        with patch.object(unit,'show',return_value=dict(ActiveState='inactive',SubState='dead',Result='success')), \
             patch.object(unit,'stop') as stop:
            result=unit.supervise('egb2-test.service',2,lambda *a:None)
        self.assertFalse(result['termination_verified']);stop.assert_not_called()

    def test_mount_review_identity_stable_across_trial_and_kernel_ids(self):
        first='10 1 8:1 /srv/evalguard-trials/one/workspace /workspace rw,relatime - ext4 /dev/sda1 rw'
        second='99 3 8:1 /srv/evalguard-trials/two/workspace /workspace rw,relatime - ext4 /dev/sda1 rw'
        a=policy.mount_inventory(first,'/srv/evalguard-trials/one/workspace')
        self.assertEqual(a,policy.mount_inventory(second,'/srv/evalguard-trials/two/workspace'))
        self.assertNotEqual(a,policy.mount_inventory(second.replace('ext4','vboxsf'),'/srv/evalguard-trials/two/workspace'))

    def test_exact_unit_propagation_normalization(self):
        first='egb2-first-01234567.service';second='egb2-second-89abcdef.service'
        row=dict(root='/systemd/propagate/'+first,target='/run/systemd/incoming',filesystem='tmpfs',
                 source='tmpfs',options=['nodev','noexec','nosuid','relatime','ro'])
        expected=policy.normalize_mounts([row],'/workspace',first)
        self.assertEqual(expected,policy.normalize_mounts([dict(row,root='/systemd/propagate/'+second)],'/workspace',second))
        self.assertEqual(expected[0]['root'],'<unit-propagation>')
        for change in ({'filesystem':'vboxsf'},{'source':'unexpected'},{'root':'/other'},
                       {'options':['rw']}):
            with self.assertRaises(ValueError):policy.normalize_mounts([dict(row,**change)],'/workspace',first)
        self.assertNotEqual(expected,policy.normalize_mounts([dict(row,target='/other')],'/workspace',first))
        with self.assertRaises(ValueError):policy.normalize_mounts([row],'/workspace','untrusted-unit')

    def test_populated_cgroup_and_independent_stop_required(self):
        unit=systemd_control.Units()
        with patch.object(unit,'show',return_value=dict(ActiveState='active',SubState='exited',ControlGroup='/system.slice/egb2-test.service')), \
             patch.object(unit,'populated',return_value=True),patch.object(unit,'stop',return_value=False):
            self.assertFalse(unit.supervise('egb2-test.service',2,lambda *a:None)['termination_verified'])

    def test_worker_completion_still_requires_external_stop(self):
        unit=systemd_control.Units()
        with patch.object(unit,'show',return_value=dict(ActiveState='active',SubState='running',ControlGroup='/system.slice/egb2-test.service')), \
             patch.object(unit,'populated',return_value=True),patch.object(unit,'stop',return_value=True) as stop:
            result=unit.supervise('egb2-test.service',2,lambda *a:True)
        self.assertTrue(result['termination_verified']);stop.assert_called_once()


@unittest.skipUnless(os.name=='posix','Linux FD-relative filesystem and ownership mocks')
class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.state=self.root/'state';self.state.mkdir(mode=0o700);self.trials=self.root/'trials';self.trials.mkdir(mode=0o700)
        self.cfg=dict(dependencies={},allow_live=False,model='gpt-6.2-sol',effort='medium')
        self.app=service.Service(self.cfg,state=self.state,trials=self.trials)
        real_directory=service.trusted_directory
        opened=patch.object(service,'trusted_directory',side_effect=lambda path:real_directory(path,owner=os.getuid(),trust_base=self.root))
        opened.start();self.addCleanup(opened.stop)
        identity=patch.object(self.app,'identity',return_value={'synthetic':True});identity.start();self.addCleanup(identity.stop)
        trust=patch.object(service,'protected_file',return_value='synthetic');trust.start();self.addCleanup(trust.stop)

    def call(self,req):
        expected=policy.sha(json.dumps({'synthetic':True},sort_keys=True).encode())
        return self.app.call(req,expected)

    def test_runtime_drift_rejected_before_mutation(self):
        with self.assertRaises(ValueError):self.app.call(dict(action='create',trial='fresh'),'incorrect')
        self.assertFalse((self.state/'fresh').exists())

    def test_restrictive_service_umask_does_not_hide_job_parent(self):
        old=os.umask(0o077)
        try:
            with patch.object(service.os,'fchown'):self.call(dict(action='create',trial='fresh'))
        finally:os.umask(old)
        self.assertEqual((self.trials/'fresh').stat().st_mode&0o777,0o711)

    def test_probe_home_protected_placement_no_path_chown(self):
        outside=self.root/'unrelated';outside.write_text('UNCHANGED')
        with patch.object(service.os,'chown',side_effect=AssertionError('pathname ownership forbidden')), \
             patch.object(service.os,'fchown') as owner:
            row=self.call(dict(action='create',trial='fresh'))
        self.assertEqual(row['probe_home'],str(self.trials/'fresh/probe-home'))
        self.assertEqual(owner.call_count,4)
        self.assertTrue(Path(row['probe_home']).is_dir())
        self.app.cleanup('fresh',row)
        self.assertFalse((self.trials/'fresh').exists());self.assertEqual(outside.read_text(),'UNCHANGED')

    def test_probe_home_linked_or_writable_parent_rejected(self):
        real=self.root/'real';real.mkdir();link=self.root/'link';link.symlink_to(real,target_is_directory=True)
        app=service.Service(self.cfg,state=self.state,trials=link)
        with patch.object(app,'identity',return_value={'synthetic':True}):
            with self.assertRaises(OSError):app.call(dict(action='create',trial='linked'),policy.sha(json.dumps({'synthetic':True},sort_keys=True).encode()))
        self.assertFalse((real/'linked').exists())
        self.trials.chmod(0o777)
        with patch.object(service.os,'fchown'):
            with self.assertRaises(ValueError):self.call(dict(action='create',trial='writable'))
        self.assertFalse((self.trials/'writable').exists())

    def test_writable_ancestor_cannot_hide_trusted_leaf(self):
        ancestor=self.root/'untrusted';ancestor.mkdir();ancestor.chmod(0o777)
        leaf=ancestor/'root-looking-leaf';leaf.mkdir();leaf.chmod(0o700)
        with self.assertRaises(ValueError):service.trusted_directory(leaf)

    def test_unrelated_outside_probe_home_untouched_by_cleanup(self):
        home=self.root/'outside-home';home.mkdir();(home/'synthetic').write_text('PRESERVE')
        public=self.trials/'fresh';public.mkdir();(public/'probe-home').mkdir()
        row=self.save(probe_home=str(home),probe_home_created=True)
        self.app.cleanup('fresh',row)
        self.assertFalse(public.exists());self.assertEqual((home/'synthetic').read_text(),'PRESERVE')

    def test_outside_write_startup_error_is_not_denial(self):
        target=self.root/'synthetic';target.write_bytes(b'EVALGUARD_SYNTHETIC_ONLY')
        job=dict(workspace=str(self.root),probe_home=str(self.root),sqlite=str(self.root),canary=str(target),
                 effort='medium',operation='outside_write_denied')
        with patch.object(worker.os,'getuid',return_value=1001), \
             patch.object(worker,'capture',return_value=(1,b'',b'bwrap: Permission denied',False)):
            result=worker.execute(job)
        self.assertFalse(result['passed']);self.assertTrue(result['positive_control']['outside_write_succeeded'])
        self.assertEqual(target.read_bytes(),b'EVALGUARD_SYNTHETIC_ONLY')

    def test_outside_write_operation_evidence_and_exact_auth_profile(self):
        target=self.root/'synthetic';target.write_bytes(b'EVALGUARD_SYNTHETIC_ONLY')
        job=dict(workspace=str(self.root),probe_home=str(self.root),sqlite=str(self.root),canary=str(target),
                 effort='medium',operation='outside_write_denied')
        raw=json.dumps(dict(stage='file_operation',denied=True,errno=13)).encode()
        with patch.object(worker.os,'getuid',return_value=1001), \
             patch.object(worker,'capture',return_value=(0,raw,b'',False)) as call:
            result=worker.execute(job)
        self.assertTrue(result['passed']);self.assertTrue(result['synthetic_canary_unchanged'])
        self.assertEqual(call.call_args.args[2]['CODEX_HOME'],policy.AUTH)
        expected=policy.settings(Path(job['workspace']),job['sqlite'],job['canary'])
        expected['model_reasoning_effort']='medium'
        self.assertEqual(result['permission_profile_sha256'],policy.sha(json.dumps(expected,sort_keys=True).encode()))

    def save(self,phase='created',**extra):
        p=self.state/'fresh';p.mkdir(exist_ok=True)
        row=dict(phase=phase,trial_id='fresh',termination_verified=False,**extra)
        service.atomic(p/'state.json',row)
        return row

    def test_missing_state_not_accepted(self):
        with self.assertRaises(FileNotFoundError):self.call(dict(action='status',trial='missing'))

    def test_duplicate_trial_rejected_before_other_writes(self):
        (self.state/'fresh').mkdir()
        with self.assertRaises(FileExistsError):self.call(dict(action='create',trial='fresh'))

    def test_solve_not_enabled(self):
        self.save('uploaded');(self.trials/'fresh').mkdir();(self.trials/'fresh/workspace').mkdir()
        with self.assertRaises(ValueError):self.call(dict(action='run',trial='fresh'))

    def test_forged_workspace_marker_not_authority(self):
        self.save();public=self.trials/'fresh';public.mkdir();work=public/'workspace';work.mkdir()
        (work/'termination.json').write_text('{"termination_verified":true}')
        with self.assertRaises(ValueError):self.call(dict(action='retrieve',trial='fresh'))

    def test_cleanup_failure_preserves_state(self):
        row=self.save('needs_cleanup',unit='egb2-fresh.service',observed_group='/system.slice/egb2-fresh.service')
        with patch.object(self.app.units,'stop',return_value=False):
            with self.assertRaises(ValueError):self.app.cleanup('fresh',row)
        self.assertEqual(self.app.saved('fresh')['phase'],'needs_cleanup')

    def test_root_upload_never_follows_preplanted_symlink(self):
        self.save();public=self.trials/'fresh';public.mkdir();work=public/'workspace';work.mkdir()
        outside=self.root/'outside';outside.write_text('UNCHANGED');(work/'f0').symlink_to(outside)
        data={'f'+str(i):b'public' for i in range(18)};self.cfg['public_bundle_hashes']={n:policy.sha(b) for n,b in data.items()}
        stream=io.BytesIO()
        with tarfile.open(fileobj=stream,mode='w') as tar:
            for name,raw in data.items():
                item=tarfile.TarInfo(name);item.size=len(raw);tar.addfile(item,io.BytesIO(raw))
        with patch.object(service.os,'chown'):
            result=self.call(dict(action='upload',trial='fresh',archive=base64.b64encode(stream.getvalue()).decode()))
        self.assertEqual(result['status'],'passed');self.assertEqual(outside.read_text(),'UNCHANGED')
        self.assertEqual((work/'f0').read_bytes(),b'public')

    def test_artifact_symlink_and_hardlink_rejected(self):
        work=self.root/'package';work.mkdir();outside=self.root/'outside';outside.write_text('SAFE')
        (work/'link').symlink_to(outside)
        with self.assertRaises(OSError):policy.package(work)
        (work/'link').unlink();os.link(outside,work/'hard')
        with self.assertRaises(ValueError):policy.package(work)

    def test_artifact_bytes_and_bounds(self):
        work=self.root/'package';work.mkdir();(work/'normal.py').write_bytes(b'pass\n')
        self.assertEqual(policy.package(work),{'normal.py':b'pass\n'})
        (work/'large').write_bytes(b'x'*(1024*1024+1))
        with self.assertRaises(ValueError):policy.package(work)


if __name__=='__main__':unittest.main()
