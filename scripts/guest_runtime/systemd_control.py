"""Fixed systemd249-compatible scope authority; no caller-supplied unit properties."""
import json
import subprocess
import time
from pathlib import Path
from policy import CODE, PYTHON


def command(argv,timeout=3):
    r=subprocess.run(argv,capture_output=True,timeout=timeout)
    if len(r.stdout)+len(r.stderr)>131072:raise ValueError('systemd output bound')
    return r.returncode,r.stdout.decode(errors='replace')


class Units:
    def start(self,name,job,log,deadline):
        if deadline not in (2,60,600):raise ValueError('fixed runtime required')
        argv=['/usr/bin/systemd-run','--quiet','--unit='+name,'--service-type=exec',
              '--property=User=evalsolver','--property=Group=evalsolver',
              '--property=KillMode=control-group','--property=Delegate=no','--property=RemainAfterExit=yes',
              '--property=RuntimeMaxSec='+str(deadline),'--property=TimeoutStopSec=5s',
              '--property=TasksMax=96','--property=MemoryMax=1200M','--property=MemorySwapMax=0',
              '--property=NoNewPrivileges=yes','--property=UMask=0077',
              '--property=BindPaths='+str(job.parent/'workspace')+':/workspace',
              '--property=StandardOutput=append:'+str(log),'--property=StandardError=null',
              PYTHON,'-I','-B',str(CODE/'worker.py'),str(job)]
        code,_=command(argv,timeout=15)
        if code:raise ValueError('fixed systemd service did not start')

    def show(self,name):
        code,raw=command(['/usr/bin/systemctl','show',name,
            '--property=ActiveState,SubState,ControlGroup,Result,ExecMainStatus,User,Delegate,KillMode'])
        if code:raise ValueError('systemd status unavailable')
        row=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
        if row.get('User')!='evalsolver' or row.get('Delegate')!='no' or row.get('KillMode')!='control-group':
            raise ValueError('unit control identity mismatch')
        group=row.get('ControlGroup','')
        if group and (not group.startswith('/system.slice/egb2-') or '..' in group.split('/')):
            raise ValueError('unexpected cgroup identity')
        return row

    @staticmethod
    def populated(group):
        if not group:raise ValueError('missing observed cgroup')
        p=Path('/sys/fs/cgroup')/group.lstrip('/')/'cgroup.events'
        if not p.exists():return False
        fields=dict(line.split() for line in p.read_text().splitlines())
        if fields.get('populated') not in ('0','1'):raise ValueError('cgroup population unknown')
        return fields['populated']=='1'

    def stop(self,name,group):
        # SSH interruption never authorizes termination. Use systemd's known control-group.
        command(['/usr/bin/systemctl','stop',name],timeout=8)
        command(['/usr/bin/systemctl','kill','--kill-who=all','--signal=KILL',name],timeout=3)
        stop=time.monotonic()+8
        while time.monotonic()<stop:
            try:row=self.show(name)
            except ValueError:
                code,load=command(['/usr/bin/systemctl','show','--property=LoadState','--value',name])
                if load.strip()=='not-found' and not self.populated(group):return True
                return False
            if row['ActiveState'] in ('inactive','failed') and not self.populated(group):return True
            time.sleep(.1)
        return False

    def supervise(self,name,deadline,observe):
        end=time.monotonic()+deadline+8;group=None;seen_populated=False;expired=False
        while time.monotonic()<end:
            row=self.show(name)
            if row.get('ControlGroup'):
                group=row['ControlGroup'];seen_populated|=self.populated(group)
            completed=observe(row,group,seen_populated)
            if completed:break
            if row['ActiveState'] in ('inactive','failed') or row.get('SubState')=='exited':break
            time.sleep(.1)
        else:expired=True
        # Even a very fast main exit is insufficient without a previously observed populated cgroup.
        terminated=bool(group and seen_populated and self.stop(name,group))
        return dict(termination_verified=terminated,cgroup_empty=terminated,observed_group=group,
                    observed_populated=seen_populated,external_deadline=expired,
                    systemd_result=row.get('Result'),exec_main_status=row.get('ExecMainStatus'))
