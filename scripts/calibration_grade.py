"""Bounded host grading supervisor; unchanged trusted grader runs in a child process."""
import argparse
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from container_case import command
from calibration_process import ProcessTree


def clean_owned(label, command_function=command, audit=None):
    """Remove only containers carrying this unguessable coordinator label; verify absence."""
    code, raw, _ = command_function(['docker', 'ps', '-aq', '--no-trunc', '--filter', 'label='+label], timeout=3)
    if audit is not None:audit.append({'operation':'list_owned','exit_code':code,
                                       'container_ids':raw.decode(errors='replace').split()})
    if code: return False
    ids = raw.decode().split()
    if any(not re.fullmatch(r'[a-f0-9]{64}', cid) for cid in ids): return False
    for cid in ids:
        code, _, _ = command_function(['docker', 'rm', '-f', cid], timeout=3)
        if audit is not None:audit.append({'operation':'remove_owned','container_id':cid,'exit_code':code})
        if code: return False
    code, raw, _ = command_function(['docker', 'ps', '-aq', '--no-trunc', '--filter', 'label='+label], timeout=3)
    if audit is not None:audit.append({'operation':'verify_absence','exit_code':code,
                                       'container_ids':raw.decode(errors='replace').split()})
    return code == 0 and not raw.strip()


def supervised_grade(package, evidence, image, budget_seconds):
    if type(budget_seconds) not in (int,float) or not math.isfinite(budget_seconds) or budget_seconds < 1:
        raise ValueError('finite positive grading deadline required')
    evidence = Path(evidence)
    if evidence.exists(): raise FileExistsError('fresh grading directory required')
    label = 'evalguard.calibration.owner='+uuid.uuid4().hex
    argv = [sys.executable, '-B', str(Path(__file__).resolve()), '--worker',
            '--package', str(package), '--evidence', str(evidence), '--image', image, '--label', label]
    options = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' \
              else {'start_new_session': True}
    started = time.monotonic()
    status = 'completed'; stopped = False; cleanup = False; audit=[]
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=out, stderr=err, **options)
        tree = None
        try:
            tree = ProcessTree(process)
            process.stdin.write(b'GO\n'); process.stdin.flush(); process.stdin.close()
            while process.poll() is None:
                if time.monotonic()-started >= budget_seconds:
                    status = 'deadline'; break
                if out.tell()+err.tell() > 1024*1024:
                    status = 'capture_limit'; break
                time.sleep(.05)
            stopped = tree.stop()
            # Give already-issued daemon creates time to settle after client-tree termination.
            # This is a bounded audit/cleanup window, not a claim of daemon crash immunity.
            until = time.monotonic()+35 if status != 'completed' else time.monotonic()
            while True:
                cleanup = clean_owned(label,audit=audit)
                if time.monotonic() >= until: break
                time.sleep(.25)
        except Exception:
            status = 'invalid'
            try:
                if tree: stopped = tree.stop()
                else:
                    process.kill(); process.wait(timeout=5)
                    stopped = True  # Worker never received GO; no Docker child can exist.
            except Exception: stopped = False
            cleanup = False
        finally:
            if tree: tree.close()
        receipt = dict(synthetic=False, status=status, worker_exit=process.poll(),
                       worker_termination_verified=stopped, container_cleanup_verified=cleanup,
                       elapsed_seconds=round(time.monotonic()-started, 3),
                       grading_deadline_seconds=budget_seconds,
                       label=label, raw_stdout_or_stderr_retained=False)
        receipt['cleanup_checks']=audit
    return receipt


def worker(package, evidence, image, label):
    if not re.fullmatch(r'evalguard\.calibration\.owner=[a-f0-9]{32}', label):
        raise ValueError('invalid container ownership label')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', image): raise ValueError('immutable image required')
    import candidate_executor
    original = candidate_executor.command

    def owned_command(argv, **kwargs):
        if argv[:2] == ['docker', 'create']:
            argv = [*argv[:2], '--label', label, *argv[2:]]
        return original(argv, **kwargs)

    candidate_executor.command = owned_command
    from trusted_grade import grade
    grade(package, evidence, image=image, mode='staged', timeout=30, workers=4, batch_size=8)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', action='store_true', required=True)
    for name in ('package', 'evidence', 'image', 'label'): parser.add_argument('--'+name, required=True)
    a = parser.parse_args()
    if sys.stdin.buffer.readline(4) != b'GO\n': raise ValueError('supervisor handshake required')
    worker(a.package, a.evidence, a.image, a.label)
