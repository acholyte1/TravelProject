"""Bound the lifetime of a Windows regression worker and all its descendants."""
import ctypes
from ctypes import wintypes as win
import os
import re
import sys
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import mkdtemp


class Limits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
        ("flags", win.DWORD), ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t),
        ("max_processes", win.DWORD), ("affinity", ctypes.c_size_t),
        ("priority", win.DWORD), ("scheduling", win.DWORD),
        ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4),
    ]


class Accounting(ctypes.Structure):
    _fields_ = [("times", ctypes.c_int64 * 4), ("faults", win.DWORD), ("total", win.DWORD),
                ("active", win.DWORD), ("terminated", win.DWORD)]


def api(name, result, *args):
    fn = getattr(ctypes.WinDLL("kernel32", use_last_error=True), name)
    fn.restype, fn.argtypes = result, args
    return fn


def checked(value):
    if not value:
        raise ctypes.WinError(ctypes.get_last_error())
    return value


@contextmanager
def job(proc):
    if not isinstance(proc.pid, int):  # offline runner checks supply a process double
        yield
        return
    create = api("CreateJobObjectW", win.HANDLE, win.LPVOID, win.LPCWSTR)
    assign = api("AssignProcessToJobObject", win.BOOL, win.HANDLE, win.HANDLE)
    configure = api("SetInformationJobObject", win.BOOL, win.HANDLE, win.INT, win.LPVOID, win.DWORD)
    query = api("QueryInformationJobObject", win.BOOL, win.HANDLE, win.INT, win.LPVOID, win.DWORD, win.LPVOID)
    terminate = api("TerminateJobObject", win.BOOL, win.HANDLE, win.UINT)
    close = api("CloseHandle", win.BOOL, win.HANDLE)
    handle = checked(create(None, None))
    try:
        limits = Limits(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        checked(configure(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
        checked(assign(handle, int(proc._handle)))
        try:
            yield handle
        finally:
            info = Accounting()
            def active():
                checked(query(handle, 1, ctypes.byref(info), ctypes.sizeof(info), None))
                return info.active
            deadline = time.monotonic()+15
            if active():
                checked(terminate(handle, 1))
                while active():
                    if time.monotonic() >= deadline:
                        raise TimeoutError("job members remained")
                    time.sleep(.05)
                print("FORCED job terminated, active=0", flush=True)
                if proc.returncode == 0:
                    raise RuntimeError("worker left a running child")
    finally:
        checked(close(handle))


@contextmanager
def scratch_directory():
    path = Path(mkdtemp(prefix="travel-supervisor-"))
    try:
        yield str(path)
    finally:
        errors = []
        def remove():
            try:
                shutil.rmtree(path)
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=remove,daemon=True)
        thread.start()
        thread.join(5)
        if thread.is_alive() or errors or path.exists():
            raise RuntimeError(f"worker directory cleanup failed: {errors}")
        print("CLEANUP scratch removed", flush=True)


_ABORT = re.compile(r"(?:test_\w+ \([\w.]+\) \.\.\. )?ABORT-WORKER pair failed")


def is_abort(line):
    return _ABORT.fullmatch(line.rstrip("\r\n")) is not None


# Windows venv launchers can create their interpreter before Popen returns.
# Start the base interpreter without site hooks and gate the *launch* of the venv.
_BOOT = """
import os, subprocess, sys, time
gate = os.environ.pop("TRAVEL_JOB_READY")
deadline = time.monotonic()+10
while not os.path.isfile(gate):
    if time.monotonic() >= deadline:
        raise TimeoutError("Supervisor did not attach job")
    time.sleep(.02)
raise SystemExit(subprocess.call(sys.argv[1:]))
"""


def supervise_process(cmd, group, limit, completed):
    with scratch_directory() as scratch:
        gate = Path(scratch) / "job-ready"
        env = dict(os.environ, TEMP=scratch, TMP=scratch, TMPDIR=scratch,
                   TRAVEL_JOB_READY=str(gate))
        print(f"START {group} timeout={limit}s", flush=True)
        proc = subprocess.Popen([sys._base_executable, "-I", "-S", "-c", _BOOT, *cmd],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf8", errors="replace", env=env)
        markers = []
        failing = threading.Event()
        def drain():
            for line in proc.stdout:
                print(line,end="",flush=True)
                if line.startswith("COMPLETE "):
                    markers.append(line.strip())
                if is_abort(line):
                    failing.set()

        reader = threading.Thread(target=drain,daemon=True)
        code = None
        try:
            with job(proc):
                gate.touch()
                reader.start()
                deadline = time.monotonic()+limit
                while True:
                    if failing.is_set():
                        deadline = min(deadline,time.monotonic()+10)
                    remaining = deadline-time.monotonic()
                    if remaining <= 0:
                        print(f"TIMEOUT {group} pid={proc.pid}",flush=True)
                        if proc.poll() is None:
                            result = subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],
                                                    timeout=25,check=False,stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.PIPE)
                            print("taskkill exit", result.returncode,flush=True)
                        break
                    try:
                        code = proc.wait(timeout=min(1,remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
        finally:
            if isinstance(proc.pid,int):
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=4)
            if reader.ident is not None:
                reader.join(10)
            if not reader.is_alive() and isinstance(proc.pid,int):
                proc.stdout.close()
        print(f"WORKER {group} exit={proc.returncode} abort={failing.is_set()}",flush=True)
        return not reader.is_alive() and not failing.is_set() and completed(group,code,markers)
