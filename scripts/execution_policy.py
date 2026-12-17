"""Trusted runtime policy; candidate code cannot import this host module."""
from collections import Counter
import math
from datetime import datetime

DEFAULT_CASE_TIMEOUT_SECONDS = 30
DEFAULT_WORKERS = 4
DEFAULT_STAGE_BATCH = 8
CPU_NANO = 1_000_000_000
MEMORY_BYTES = 512 * 1024 * 1024
PID_LIMIT = 64


def require_timeout(value):
    if not math.isfinite(value) or value <= 0:
        raise ValueError('case timeout must be finite and positive')
    return value


def observed_controls(inspection):
    host=inspection['HostConfig']
    return dict(user=inspection['Config']['User'], image=inspection['Image'],
                mounts=inspection['Mounts'], network_mode=host['NetworkMode'],
                cap_drop=host['CapDrop'], security_opt=host['SecurityOpt'],
                memory=host['Memory'], memory_swap=host['MemorySwap'],
                nano_cpus=host['NanoCpus'], pids_limit=host['PidsLimit'],
                privileged=host['Privileged'])


def control_errors(observed,image_id):
    expected=dict(user='1000:1000',image=image_id,mounts=[],network_mode='none',
                  memory=MEMORY_BYTES,memory_swap=MEMORY_BYTES,nano_cpus=CPU_NANO,
                  pids_limit=PID_LIMIT,privileged=False)
    errors=[key for key,value in expected.items() if observed.get(key)!=value]
    if 'ALL' not in [str(x).upper() for x in (observed.get('cap_drop') or [])]:
        errors.append('cap_drop')
    if not any(str(x).split('=')[0]=='no-new-privileges' and str(x).lower() not in ('no-new-privileges=false','no-new-privileges=0')
               for x in (observed.get('security_opt') or [])):
        errors.append('security_opt')
    return errors


def abnormal_exit(state):
    if state.get('OOMKilled'):
        return 'candidate_resource_exhaustion: Docker OOMKilled'
    code=state.get('ExitCode')
    # Docker uses 128+signal for signal deaths. Reserve those statuses for
    # abnormal execution; do not enforce an exact application validation code.
    if type(code) is int and code<0:
        return 'candidate_abnormal_termination: negative exit '+str(code)
    return None


def signal_style_exit(state):
    code=state.get('ExitCode')
    return type(code) is int and 129<=code<=192


def container_runtime_seconds(state):
    try:
        start=datetime.fromisoformat(state['StartedAt'].replace('Z','+00:00'))
        end=datetime.fromisoformat(state['FinishedAt'].replace('Z','+00:00'))
        if start.year<=1 or end.year<=1 or end<start:
            return None
        return (end-start).total_seconds()
    except (KeyError,TypeError,ValueError,OverflowError):
        return None


def timeout_attributable(state,deadline):
    seconds=container_runtime_seconds(state)
    return seconds is not None and seconds>=deadline-min(1.0,deadline*.1)


def known_missing_path(stderr,path):
    """Conservative Docker diagnostic classification; verify on installed engine."""
    text=stderr.decode('utf-8',errors='replace').lower() if isinstance(stderr,bytes) else str(stderr).lower()
    return path.lower() in text and ('could not find the file' in text or 'no such file or directory' in text)


def summarize_cases(expected,cases,executions,scope,errors=()):
    """Only complete success or a genuine staged failure can become authoritative."""
    infra=list(errors)
    ids=[c.get('case_id') for c in cases]
    observed=[e.get('case_id') for e in executions]
    if not expected or len(set(expected))!=len(expected):
        infra.append('invalid expected case inventory')
    if len(ids)!=len(set(ids)) or Counter(observed)!=Counter(ids):
        infra.append('execution/receipt identity mismatch')
    if scope in ('full','staged','diagnostic'):
        if ids!=list(expected[:len(ids)]) or len(ids)>len(expected):
            infra.append('case identities/order differ from expected inventory')
    else:
        infra.append('unknown suite scope')
    if scope!='staged' and ids!=list(expected):
        infra.append('incomplete requested suite')
    if not ids:
        infra.append('empty execution')
    infra.extend(str(c['infrastructure_error']) for c in cases if c.get('infrastructure_error'))
    infra.extend(str(e['infrastructure_error']) for e in executions if e.get('infrastructure_error'))
    if any(type(c.get('passed')) is not bool for c in cases):
        infra.append('non-Boolean or missing case verdict')
    # Even a buggy assertion loop must not turn an explicit execution failure into a pass.
    by_id={c.get('case_id'):c for c in cases}
    if any(e.get('execution_error') and by_id.get(e.get('case_id'),{}).get('passed') is True for e in executions):
        infra.append('execution failure incorrectly accepted by assertions')
    complete=ids==list(expected) and bool(ids)
    failed=any(c.get('passed') is False for c in cases)
    if infra:
        status='invalid'; authoritative=False; benchmark=None; selected_reward=0
    elif scope=='diagnostic':
        status='diagnostic';authoritative=False;benchmark=None;selected_reward=int(complete and not failed)
    elif failed:
        status='failure';authoritative=True;benchmark=0;selected_reward=0
    elif complete:
        status='success';authoritative=True;benchmark=1;selected_reward=1
    else:
        status='unresolved';authoritative=False;benchmark=None;selected_reward=0
    return dict(status=status,authoritative=authoritative,benchmark_reward=benchmark,
                reward=selected_reward,diagnostic_reward=selected_reward if scope=='diagnostic' else None,
                expected_case_count=len(expected),executed_case_count=len(ids),full_suite_completed=complete and scope!='diagnostic',
                unexecuted_case_ids=[x for x in expected if x not in set(ids)],
                infrastructure_errors=list(dict.fromkeys(infra)))
