"""Windows job object for one command: a memory cap for its whole process tree, and no process left behind.

A test that reproduces a hang (`xs.extend(xs)` in a thread) can keep allocating until the machine runs out of memory.
Inside the job the allocation fails instead: the test gets a MemoryError and the run goes on."""
from __future__ import annotations

import ctypes
import os
import sys

CREATE_SUSPENDED = 0x4
_LIMIT_JOB_MEMORY, _KILL_ON_CLOSE = 0x200, 0x2000


class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


class _MemStatus(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32)] + [
        (n, ctypes.c_uint64) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                                       "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]


def available() -> bool:
    return sys.platform == "win32"


def pid_alive(pid: int) -> bool:
    """Does the process exist? (os.kill(pid, 0) would END it on Windows.) Unknown counts as alive."""
    if not available():
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            return False
        except OSError:
            pass
        return True
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ctypes.get_last_error() != 87  # ERROR_INVALID_PARAMETER: no such process
    code = ctypes.c_uint32()
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    ok = k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return not ok or code.value == 259  # STILL_ACTIVE


def default_cap() -> int:
    st = _MemStatus(dwLength=ctypes.sizeof(_MemStatus))
    ok = ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(st))
    return max(int(st.ullTotalPhys // 4), 2 * 1024 ** 3) if ok else 0  # a quarter of the RAM


class Job:
    """Create, `start(process)` (it must have been created suspended), `close()`."""

    def __init__(self, max_bytes: int):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.CreateJobObjectW.restype = ctypes.c_void_p
        self.k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        self.k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.h = self.k.CreateJobObjectW(None, None)
        self.active = False
        if self.h:
            info = _Extended()
            info.Basic.LimitFlags = _KILL_ON_CLOSE | (_LIMIT_JOB_MEMORY if max_bytes else 0)
            info.JobMemoryLimit = max_bytes
            self.active = bool(self.k.SetInformationJobObject(self.h, 9, ctypes.byref(info), ctypes.sizeof(info)))

    def start(self, proc) -> None:
        """Put the suspended process in the job, then let it run. It always runs, even if the job is refused."""
        handle = int(proc._handle)
        try:
            if self.active:
                self.active = bool(self.k.AssignProcessToJobObject(self.h, handle))
        finally:
            nt = ctypes.WinDLL("ntdll")
            nt.NtResumeProcess.argtypes = [ctypes.c_void_p]
            nt.NtResumeProcess(handle)

    def close(self) -> None:
        if self.h:
            self.k.CloseHandle(self.h)
            self.h = None
