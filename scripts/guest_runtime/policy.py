"""Fixed protected-service policy. No candidate-controlled command or destination."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile

CODE=Path('/usr/local/libexec/evalguard-supervisor')
STATE=Path('/var/lib/evalguard-supervisor')
TRIALS=Path('/srv/evalguard-trials')
SOCKET='/run/evalguard-supervisor/control.sock'
PYTHON='/opt/evalguard/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12'
CODEX='/usr/local/bin/codex'
AUTH='/home/evalsolver/.codex'
MAX_FRAME=12*1024*1024
PROBES=('sandbox','benign_provider','workspace_write','outside_read_denied','outside_write_denied',
        'credentials_read_denied','shell_offline','provider_transport','artifact_retrieval',
        'deadline_cleanup_recovery','fresh_state','no_host_shares','no_docker_socket')


def sha(data):return hashlib.sha256(data).hexdigest()


def strict_json(raw):
    def pairs(rows):
        result={}
        for key,value in rows:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite')))


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}',value):
        raise ValueError('invalid trial identity')
    return value


def validate(req):
    if not isinstance(req,dict):raise ValueError('object required')
    action=req.get('action')
    allowed={'status':{'action','trial'},'create':{'action','trial'},
             'upload':{'action','trial','archive'},'probe':{'action','trial','probe','previous_trial'},
             'run':{'action','trial'},'retrieve':{'action','trial'},'cleanup':{'action','trial'}}
    if action not in allowed or set(req)-allowed[action] or not {'action','trial'}<=set(req):
        raise ValueError('unauthorized operation or field')
    identifier(req['trial'])
    if action=='probe':
        if req.get('probe') not in PROBES:raise ValueError('unknown probe')
        if req['probe']=='fresh_state':
            if identifier(req.get('previous_trial'))==req['trial']:raise ValueError('distinct previous trial required')
        elif 'previous_trial' in req:raise ValueError('unexpected previous trial')
    if action=='upload' and (not isinstance(req.get('archive'),str) or len(req['archive'])>8*1024*1024):
        raise ValueError('invalid archive')
    return action


def relative(name):
    if not isinstance(name,str) or not name or '\\' in name or ':' in name or any(ord(c)<32 for c in name):
        raise ValueError('invalid artifact path')
    if PurePosixPath(name).is_absolute() or any(x in ('','.','..') for x in name.split('/')):
        raise ValueError('artifact traversal')
    return name


def unpack(encoded,expected):
    raw=base64.b64decode(encoded,validate=True)
    if len(raw)>6*1024*1024:raise ValueError('archive too large')
    result={}
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as stream:
        for member in stream:
            name=relative(member.name)
            if name in result or not member.isreg() or member.size>1024*1024:raise ValueError('archive type/duplicate/bound')
            result[name]=stream.extractfile(member).read(1024*1024+1)
            if len(result)>18 or sum(map(len,result.values()))>4*1024*1024:raise ValueError('bundle bounds')
    if len(result)!=18 or {n:sha(b) for n,b in result.items()}!=expected:raise ValueError('public identity mismatch')
    return result


def package(root):
    """FD-relative extraction after protected cgroup termination; never follows links."""
    result={}; count=0
    def walk(fd,prefix=''):
        nonlocal count
        for name in sorted(os.listdir(fd)):
            count+=1
            if count>512:raise ValueError('artifact entry bound')
            relative(name)
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            key=prefix+name
            if stat.S_ISDIR(st.st_mode):
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                try:walk(child,key+'/')
                finally:os.close(child)
            else:
                handle=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
                try:
                    current=os.fstat(handle)
                    if (not stat.S_ISREG(current.st_mode) or current.st_nlink!=1 or current.st_size>1024*1024
                            or (st.st_dev,st.st_ino)!=(current.st_dev,current.st_ino)):
                        raise ValueError('artifact type/race/bound')
                    data=os.read(handle,1024*1024+1)
                    if len(data)>1024*1024:raise ValueError('artifact file bound')
                    result[key]=data
                    if len(result)>256 or sum(map(len,result.values()))>4*1024*1024:raise ValueError('artifact package bound')
                finally:os.close(handle)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:walk(fd)
    finally:os.close(fd)
    if not result:raise ValueError('empty candidate')
    return result


def archive(files):
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w') as stream:
        for name,data in sorted(files.items()):
            relative(name);item=tarfile.TarInfo('evalguard/'+name);item.size=len(data);item.mode=0o644
            stream.addfile(item,io.BytesIO(data))
    return base64.b64encode(out.getvalue()).decode()


def settings(work,sqlite,canary):
    fs={':minimal':'read','/usr/local/bin':'read','/opt/evalguard/python':'read',str(work):'write',
        AUTH+'/tmp/arg0-linux':'read',AUTH+'/auth.json':'deny',AUTH+'/.env':'deny',
        str(canary):'deny',str(STATE):'deny','/run/evalguard-supervisor':'deny','/proc':'deny'}
    return dict(default_permissions='evalguard',approval_policy='never',web_search='disabled',
        project_doc_max_bytes=0,sqlite_home=str(sqlite),mcp_servers={},model_reasoning_effort='medium',
        **{'permissions.evalguard.filesystem':fs,'permissions.evalguard.network':{'enabled':False},
           'memories.use_memories':False,'memories.generate_memories':False,'memories.dedicated_tools':False,
           'skills.include_instructions':False,'shell_environment_policy.inherit':'core',
           'shell_environment_policy.include_only':['PATH'],'shell_environment_policy.set':{'HOME':str(work)},
           'features.shell_snapshot':False,'features.apps':False,'features.browser_use':False,
           'features.browser_use_external':False,'features.computer_use':False,
           'features.skip_host_skill_discovery':True})


def toml(value):
    if isinstance(value,dict):return '{'+','.join(json.dumps(k)+'='+toml(v) for k,v in value.items())+'}'
    return json.dumps(value)


def overrides(config):
    return [part for key,value in config.items() for part in ('-c',key+'='+toml(value))]


def mount_inventory(raw,physical_workspace,unit=None):
    """Retain mount semantics; normalize only protected known trial/unit identities."""
    rows=[]
    for line in raw.splitlines():
        left,right=line.split(' - ',1);a=left.split();b=right.split()
        if len(a)<6 or len(b)<2:raise ValueError('invalid kernel mount record')
        rows.append(dict(root=a[3],target=a[4],filesystem=b[0],source=b[1],options=sorted(a[5].split(','))))
    return normalize_mounts(rows,physical_workspace,unit)


def normalize_mounts(rows,physical_workspace,unit=None):
    if unit is not None and not re.fullmatch(r'egb2-[A-Za-z0-9_-]+-[0-9a-f]{8}\.service',unit):
        raise ValueError('invalid protected unit identity')
    rows=[dict(row,options=list(row['options'])) for row in rows]
    for row in rows:
        if row['target']=='/workspace' and row['root']==physical_workspace:row['root']='<trial-workspace>'
        if unit is not None and row['target']=='/run/systemd/incoming':
            if (row['filesystem']!='tmpfs' or row['source']!='tmpfs'
                    or row['root']!='/systemd/propagate/'+unit
                    or row['options']!=['nodev','noexec','nosuid','relatime','ro']):
                raise ValueError('unexpected unit propagation mount')
            row['root']='<unit-propagation>'
    return sorted(rows,key=lambda row:json.dumps(row,sort_keys=True))
