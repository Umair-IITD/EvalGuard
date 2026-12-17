#!/opt/evalguard/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12
"""Unprivileged fixed client. Peer-root verified; never executes request commands."""
import json
import os
import socket
import struct
import sys

LIMIT=12*1024*1024
SOCKET='/run/evalguard-supervisor/control.sock'


def request(raw):
    if os.getuid()!=1001 or not 0<len(raw)<=LIMIT:raise ValueError('invalid client identity/request size')
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.settimeout(730);connection.connect(SOCKET)
        peer=struct.unpack('3i',connection.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        if peer[1]!=0:raise ValueError('protected server peer is not root')
        connection.sendall(struct.pack('!I',len(raw))+raw)
        def exact(size):
            out=bytearray()
            while len(out)<size:
                chunk=connection.recv(size-len(out))
                if not chunk:raise ValueError('truncated server reply')
                out.extend(chunk)
            return bytes(out)
        size=struct.unpack('!I',exact(4))[0]
        if not 0<size<=LIMIT:raise ValueError('response bounds')
        return json.loads(exact(size))


if __name__=='__main__':
    try:answer=request(sys.stdin.buffer.read(LIMIT+1))
    except Exception:
        answer=dict(status='invalid',synthetic=False,termination_verified=False,
                    reason_code='protected_transport_unverified')
    print(json.dumps(answer,sort_keys=True))
