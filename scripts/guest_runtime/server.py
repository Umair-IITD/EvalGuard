"""Root UNIX service; bounded one-request protocol and exclusive lifecycle writer."""
import json
import os
from pathlib import Path
import socket
import stat
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from policy import MAX_FRAME, SOCKET, STATE, TRIALS, strict_json
from service import Service, protected_file


def receive(connection):
    def exact(size):
        result=bytearray()
        while len(result)<size:
            chunk=connection.recv(size-len(result))
            if not chunk:raise ValueError('truncated frame')
            result.extend(chunk)
        return bytes(result)
    size=struct.unpack('!I',exact(4))[0]
    if not 0<size<=MAX_FRAME:raise ValueError('request bounds')
    return strict_json(exact(size))


def reply(connection,row):
    data=json.dumps(row,sort_keys=True,allow_nan=False).encode()
    if len(data)>MAX_FRAME:raise ValueError('response bounds')
    connection.sendall(struct.pack('!I',len(data))+data)


def serve():
    import fcntl
    if os.getuid()!=0:raise ValueError('administrator-provisioned service required')
    config_path=Path('/etc/evalguard-supervisor/config.json');protected_file(config_path)
    config=strict_json(config_path.read_bytes())
    if config['model']!='gpt-6.2-sol' or config['effort']!='medium' or type(config['allow_live']) is not bool:
        raise ValueError('unsupported fixed experimental configuration')
    for path in (STATE,TRIALS,Path(SOCKET).parent):
        st=path.lstat()
        if path.is_symlink() or st.st_uid!=0 or st.st_mode&0o022:raise ValueError('unprotected service directory')
    lock=(STATE/'daemon.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    service=Service(config);service.identity()
    sockpath=Path(SOCKET)
    if sockpath.exists():
        st=sockpath.lstat()
        if not stat.S_ISSOCK(st.st_mode) or st.st_uid!=0:raise ValueError('unexpected socket occupant')
        sockpath.unlink()
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as listener:
        listener.bind(SOCKET);os.chown(SOCKET,0,1001);os.chmod(SOCKET,0o660);listener.listen(4)
        while True:
            connection,_=listener.accept()
            with connection:
                connection.settimeout(5)
                pid,uid,gid=struct.unpack('3i',connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                if uid!=1001:continue
                try:
                    packet=receive(connection)
                    if not isinstance(packet,dict) or set(packet)!={'request','expected_identity_sha256'}:
                        raise ValueError('invalid protected envelope')
                    result=service.call(packet['request'],packet['expected_identity_sha256'])
                except Exception:
                    result=dict(status='invalid',synthetic=False,termination_verified=False,
                                reason_code='protected_request_rejected')
                # A lost SSH client cannot interrupt supervisor cleanup or forge successful termination.
                try:reply(connection,result)
                except (OSError,ValueError):pass


if __name__=='__main__':serve()
