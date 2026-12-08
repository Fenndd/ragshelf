"""Private Windows process tree, atomically placed in a kill-on-close job.

Uses public Win32/ctypes/CRT APIs. The job handle is never inherited and no
breakaway flag is enabled. No process discovered by PID is adopted or stopped.
"""

import ctypes as C
from ctypes import wintypes as W
import os
import subprocess
import time

K = C.WinDLL('kernel32', use_last_error=True)
SIZE = C.c_size_t
HANDLE = W.HANDLE


class SECURITY_ATTRIBUTES(C.Structure):
    _fields_ = [('nLength', W.DWORD), ('lpSecurityDescriptor', W.LPVOID), ('bInheritHandle', W.BOOL)]


class STARTUPINFO(C.Structure):
    _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR),
                ('lpTitle', W.LPWSTR), ('dwX', W.DWORD), ('dwY', W.DWORD),
                ('dwXSize', W.DWORD), ('dwYSize', W.DWORD), ('dwXCountChars', W.DWORD),
                ('dwYCountChars', W.DWORD), ('dwFillAttribute', W.DWORD),
                ('dwFlags', W.DWORD), ('wShowWindow', W.WORD), ('cbReserved2', W.WORD),
                ('lpReserved2', C.POINTER(W.BYTE)), ('hStdInput', HANDLE),
                ('hStdOutput', HANDLE), ('hStdError', HANDLE)]


class STARTUPINFOEX(C.Structure):
    _fields_ = [('StartupInfo', STARTUPINFO), ('lpAttributeList', W.LPVOID)]


class PROCESS_INFORMATION(C.Structure):
    _fields_ = [('hProcess', HANDLE), ('hThread', HANDLE), ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]


class BASIC_LIMIT(C.Structure):
    _fields_ = [('PerProcessUserTimeLimit', C.c_int64), ('PerJobUserTimeLimit', C.c_int64),
                ('LimitFlags', W.DWORD), ('MinimumWorkingSetSize', SIZE), ('MaximumWorkingSetSize', SIZE),
                ('ActiveProcessLimit', W.DWORD), ('Affinity', SIZE), ('PriorityClass', W.DWORD),
                ('SchedulingClass', W.DWORD)]


class IO_COUNTERS(C.Structure):
    _fields_ = [(name, C.c_uint64) for name in ('ReadOperationCount', 'WriteOperationCount',
                'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class EXTENDED_LIMIT(C.Structure):
    _fields_ = [('BasicLimitInformation', BASIC_LIMIT), ('IoInfo', IO_COUNTERS),
                ('ProcessMemoryLimit', SIZE), ('JobMemoryLimit', SIZE),
                ('PeakProcessMemoryUsed', SIZE), ('PeakJobMemoryUsed', SIZE)]


class ACCOUNTING(C.Structure):
    _fields_ = [(name, C.c_int64) for name in ('TotalUserTime', 'TotalKernelTime',
                'ThisPeriodTotalUserTime', 'ThisPeriodTotalKernelTime')] + [
                (name, W.DWORD) for name in ('TotalPageFaultCount', 'TotalProcesses',
                                            'ActiveProcesses', 'TotalTerminatedProcesses')]


def _declare(name, args, result=W.BOOL):
    function = getattr(K, name)
    function.argtypes, function.restype = args, result
    return function


CreateJob = _declare('CreateJobObjectW', [W.LPVOID, W.LPCWSTR], HANDLE)
SetJob = _declare('SetInformationJobObject', [HANDLE, C.c_int, W.LPVOID, W.DWORD])
QueryJob = _declare('QueryInformationJobObject', [HANDLE, C.c_int, W.LPVOID, W.DWORD, W.LPVOID])
TerminateJob = _declare('TerminateJobObject', [HANDLE, W.UINT])
CloseHandle = _declare('CloseHandle', [HANDLE])
CreatePipe = _declare('CreatePipe', [C.POINTER(HANDLE), C.POINTER(HANDLE), C.POINTER(SECURITY_ATTRIBUTES), W.DWORD])
SetHandle = _declare('SetHandleInformation', [HANDLE, W.DWORD, W.DWORD])
CreateFile = _declare('CreateFileW', [W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(SECURITY_ATTRIBUTES), W.DWORD, W.DWORD, HANDLE], HANDLE)
InitializeAttributes = _declare('InitializeProcThreadAttributeList', [W.LPVOID, W.DWORD, W.DWORD, C.POINTER(SIZE)])
UpdateAttribute = _declare('UpdateProcThreadAttribute', [W.LPVOID, W.DWORD, SIZE, W.LPVOID, SIZE, W.LPVOID, W.LPVOID])
DeleteAttributes = _declare('DeleteProcThreadAttributeList', [W.LPVOID], None)
CreateProcess = _declare('CreateProcessW', [W.LPCWSTR, W.LPWSTR, W.LPVOID, W.LPVOID, W.BOOL,
                        W.DWORD, W.LPVOID, W.LPCWSTR, C.POINTER(STARTUPINFOEX), C.POINTER(PROCESS_INFORMATION)])
Wait = _declare('WaitForSingleObject', [HANDLE, W.DWORD], W.DWORD)
ExitCode = _declare('GetExitCodeProcess', [HANDLE, C.POINTER(W.DWORD)])


def _check(value):
    if not value:
        raise C.WinError(C.get_last_error())
    return value


def quote_argument(value):
    """Quote one argument by the documented Microsoft CRT backslash rules."""
    if value and not any(c in value for c in ' \t"'):
        return value
    result, slashes = ['"'], 0
    for char in value:
        if char == '\\':
            slashes += 1
            continue
        if char == '"':
            result.append('\\' * (2 * slashes + 1) + '"')
        else:
            result.append('\\' * slashes + char)
        slashes = 0
    result.append('\\' * (2 * slashes) + '"')
    return ''.join(result)


class WindowsProcessCleanupError(RuntimeError):
    """Construction failed and its job must remain owned for cleanup retry."""

    def __init__(self, process):
        super().__init__('Owned Windows process construction cleanup failed')
        self.process = process


class WindowsProcess:
    """Small stdin/stdout/poll/wait adapter; dispose only after draining its job."""

    def __init__(self, args, *, pipe_stdio=True):
        import msvcrt
        self.args = list(args)
        self.returncode = None
        self._job = self._handle = None
        self.stdin = self.stdout = None
        acquired = []
        attributes = None
        initialized = False
        created = False
        try:
            self._job = _check(CreateJob(None, None))
            limits = EXTENDED_LIMIT()
            limits.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
            _check(SetJob(self._job, 9, C.byref(limits), C.sizeof(limits)))
            security = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), None, True)
            def pipe():
                reader, writer = HANDLE(), HANDLE()
                _check(CreatePipe(C.byref(reader), C.byref(writer), C.byref(security), 0))
                acquired.extend([reader.value, writer.value])
                return reader.value, writer.value
            def null(access):
                handle = CreateFile('NUL', access, 3, C.byref(security), 3, 0, None)
                if handle == C.c_void_p(-1).value:
                    raise C.WinError(C.get_last_error())
                acquired.append(handle)
                return handle
            if pipe_stdio:
                child_in, parent_in = pipe()
                parent_out, child_out = pipe()
                _check(SetHandle(parent_in, 1, 0))
                _check(SetHandle(parent_out, 1, 0))
            else:
                child_in, child_out = null(0x80000000), null(0x40000000)
            child_err = null(0x40000000)
            size = SIZE()
            InitializeAttributes(None, 2, 0, C.byref(size))
            if not size.value:
                raise C.WinError(C.get_last_error())
            attributes = C.create_string_buffer(size.value)
            _check(InitializeAttributes(attributes, 2, 0, C.byref(size)))
            initialized = True
            jobs = (HANDLE * 1)(self._job)
            inherited = (HANDLE * 3)(child_in, child_out, child_err)
            _check(UpdateAttribute(attributes, 0, 0x2000D, jobs, C.sizeof(jobs), None, None))
            _check(UpdateAttribute(attributes, 0, 0x20002, inherited, C.sizeof(inherited), None, None))
            startup = STARTUPINFOEX()
            startup.StartupInfo.cb = C.sizeof(startup)
            startup.StartupInfo.dwFlags = 0x100  # STARTF_USESTDHANDLES
            startup.StartupInfo.hStdInput = child_in
            startup.StartupInfo.hStdOutput = child_out
            startup.StartupInfo.hStdError = child_err
            startup.lpAttributeList = C.cast(attributes, W.LPVOID)
            info = PROCESS_INFORMATION()
            command = C.create_unicode_buffer(' '.join(quote_argument(str(arg)) for arg in args))
            _check(CreateProcess(str(args[0]), command, None, None, True, 0x08080000,
                                 None, None, C.byref(startup), C.byref(info)))
            created = True
            self._handle, self.pid = info.hProcess, info.dwProcessId
            acquired.append(info.hThread)
            _check(CloseHandle(info.hThread))
            acquired.remove(info.hThread)
            for handle in (child_in, child_out, child_err):
                _check(CloseHandle(handle))
                acquired.remove(handle)
            def stream(handle, mode):
                descriptor = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_RDONLY if mode == 'r' else os.O_WRONLY))
                acquired.remove(handle)  # CRT now owns the handle.
                try:
                    return os.fdopen(descriptor, mode, encoding='utf-8', newline=None if mode == 'r' else '\n')
                except BaseException:
                    os.close(descriptor)
                    raise
            if pipe_stdio:
                self.stdin = stream(parent_in, 'w')
                self.stdout = stream(parent_out, 'r')
        except BaseException:
            if created:
                try:
                    self.terminate()
                except BaseException as cleanup_error:
                    # Preserve the job/process handles for the caller's retry.
                    # Child-facing/unused pipe handles are still closed below.
                    raise WindowsProcessCleanupError(self) from cleanup_error
            for stream in (self.stdin, self.stdout):
                if stream is not None:
                    stream.close()
            if self._handle is not None:
                CloseHandle(self._handle)
                self._handle = None
            if self._job is not None:
                CloseHandle(self._job)
                self._job = None
            raise
        finally:
            if initialized:
                DeleteAttributes(attributes)
            for handle in acquired:
                CloseHandle(handle)

    def active_count(self):
        if self._job is None:
            return 0
        info = ACCOUNTING()
        _check(QueryJob(self._job, 1, C.byref(info), C.sizeof(info), None))
        return info.ActiveProcesses

    def poll(self):
        if self.returncode is not None:
            return self.returncode
        status = Wait(self._handle, 0)
        if status == 0x102:
            return None
        if status != 0:
            raise C.WinError(C.get_last_error())
        value = W.DWORD()
        _check(ExitCode(self._handle, C.byref(value)))
        self.returncode = value.value
        return self.returncode

    def wait(self, timeout=None):
        if self.poll() is not None:
            return self.returncode
        milliseconds = 0xFFFFFFFF if timeout is None else min(0xFFFFFFFE, max(0, int(timeout * 1000)))
        status = Wait(self._handle, milliseconds)
        if status == 0x102:
            raise subprocess.TimeoutExpired(self.args, timeout)
        if status != 0:
            raise C.WinError(C.get_last_error())
        return self.poll()

    def terminate(self):
        if self._job is None:
            return
        # Always stop the job, including when its initial launcher has exited.
        _check(TerminateJob(self._job, 1))
        deadline = time.monotonic() + 5
        while self.active_count():
            if time.monotonic() >= deadline:
                raise RuntimeError('Owned Windows worker job did not drain')
            time.sleep(.01)
        self.wait(timeout=5)

    kill = terminate

    def dispose(self):
        if self._job is None:
            return
        self.terminate()
        if self._handle is not None:
            _check(CloseHandle(self._handle))
            self._handle = None
        _check(CloseHandle(self._job))
        self._job = None
