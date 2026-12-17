"""Owned process-tree supervision. Windows jobs are attached before the GO handshake."""
import ctypes
import os
import signal
import time


class ProcessTree:
    def __init__(self, process):
        self.process = process
        self.job = None
        if os.name != 'nt': return
        from ctypes import wintypes as w

        class BasicLimit(ctypes.Structure):
            _fields_ = [('ProcessTime', ctypes.c_int64), ('JobTime', ctypes.c_int64),
                ('Flags', w.DWORD), ('MinWorkingSet', ctypes.c_size_t), ('MaxWorkingSet', ctypes.c_size_t),
                ('ActiveLimit', w.DWORD), ('Affinity', ctypes.c_size_t), ('Priority', w.DWORD), ('Scheduling', w.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in
                        ('ReadOps','WriteOps','OtherOps','ReadBytes','WriteBytes','OtherBytes')]

        class Extended(ctypes.Structure):
            _fields_ = [('Basic', BasicLimit), ('IO', IO), ('ProcessMemory', ctypes.c_size_t),
                        ('JobMemory', ctypes.c_size_t), ('PeakProcess', ctypes.c_size_t), ('PeakJob', ctypes.c_size_t)]

        class Accounting(ctypes.Structure):
            _fields_ = [(name, ctypes.c_int64) for name in ('User','Kernel','PeriodUser','PeriodKernel')] + \
                       [(name, w.DWORD) for name in ('Faults','Total','Active','Terminated')]

        self.Accounting = Accounting
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        specs = {'CreateJobObjectW': ([w.LPVOID, w.LPCWSTR], w.HANDLE),
            'SetInformationJobObject': ([w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD], w.BOOL),
            'AssignProcessToJobObject': ([w.HANDLE, w.HANDLE], w.BOOL),
            'TerminateJobObject': ([w.HANDLE, w.UINT], w.BOOL),
            'QueryInformationJobObject': ([w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, w.LPVOID], w.BOOL),
            'CloseHandle': ([w.HANDLE], w.BOOL)}
        for name, (arguments, result) in specs.items():
            fn = getattr(self.kernel, name); fn.argtypes = arguments; fn.restype = result
        self.job = self.kernel.CreateJobObjectW(None, None)
        if not self.job: raise OSError('cannot create worker job')
        info = Extended(); info.Basic.Flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.kernel.SetInformationJobObject(self.job, 9, ctypes.byref(info), ctypes.sizeof(info)) \
                or not self.kernel.AssignProcessToJobObject(self.job, int(process._handle)):
            self.close()
            raise OSError('cannot contain worker tree before launch')

    def stop(self, timeout=15):
        if os.name == 'nt':
            if not self.job or not self.kernel.TerminateJobObject(self.job, 1): return False
            self.process.wait(timeout=timeout)
            until = time.monotonic()+timeout
            while time.monotonic() < until:
                info = self.Accounting()
                if not self.kernel.QueryInformationJobObject(self.job, 1, ctypes.byref(info), ctypes.sizeof(info), None):
                    return False
                if info.Active == 0: return True
                time.sleep(.02)
            return False
        # Signal the owned session even when its original leader has exited.
        try: os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError: pass
        self.process.wait(timeout=timeout)
        until = time.monotonic()+timeout
        while time.monotonic() < until:
            try: os.killpg(self.process.pid, 0)
            except ProcessLookupError: return True
            time.sleep(.02)
        return False

    def close(self):
        if self.job:
            self.kernel.CloseHandle(self.job)
            self.job = None
