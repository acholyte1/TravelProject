"""Real Windows launcher/abort diagnostics, no product process or DB required."""
import ctypes
from ctypes import wintypes as win
from contextlib import redirect_stdout
import io
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import run_regression as runner
from worker_guard import api, checked, job

OPEN = api("OpenProcess",win.HANDLE,win.DWORD,win.BOOL,win.DWORD)
CLOSE = api("CloseHandle",win.BOOL,win.HANDLE)
CONTAINS = api("IsProcessInJob",win.BOOL,win.HANDLE,win.HANDLE,ctypes.POINTER(win.BOOL))


def baseline():
    # Force the scheduler interleaving where the venv has already spawned Python.
    cmd = [sys.executable,"-c","import os,sys;print(os.getpid(),flush=True);sys.stdin.readline()"]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
        pid = int(proc.stdout.readline())
        with job(proc) as handle:
            child = checked(OPEN(0x1000,False,pid))
            try:
                inside = win.BOOL()
                checked(CONTAINS(child,handle,ctypes.byref(inside)))
                print("late attach launcher",proc.pid,"child",pid,"member",bool(inside.value))
            finally:
                CLOSE(child)
                proc.stdin.write("done\n")
                proc.stdin.flush()
                proc.wait(timeout=5)


def exercise(case):
    output = io.StringIO()
    start = time.monotonic()
    with redirect_stdout(output):
        passed = runner.supervise("current",None,command=[sys.executable,"-u",str(Path(__file__).resolve()),case],timeout=35)
    elapsed = time.monotonic()-start
    log = output.getvalue()
    print(case,log,f"elapsed={elapsed:.2f}s passed={passed}")
    assert "CLEANUP scratch removed" in log
    if case=="ordinary":
        assert passed and "abort=False" in log
    elif case=="exit":
        assert not passed and "exit=17" in log
    else:
        assert not passed and "abort=True" in log and "TIMEOUT current" in log and elapsed<25
        pids = re.search(r"PIDS (\d+) (\d+) (\d+)",log)
        assert pids
        for pid in pids.groups():
            h = OPEN(0x100000,False,int(pid))  # SYNCHRONIZE
            if h:
                try:
                    # A terminated process object may still be referenced.
                    wait = api("WaitForSingleObject",win.DWORD,win.HANDLE,win.DWORD)
                    if wait(h,2000) != 0:
                        raise AssertionError(f"worker or descendant remained: {pid}")
                    print(pid,"terminated (signaled)")
                finally:
                    CLOSE(h)
            else:
                assert ctypes.get_last_error()==87
        print("verified interpreter, nested launcher and child gone")


def child(case):
    if case=="ordinary":
        print("diagnostic: ABORT-WORKER pair failed")
        print("ABORT-WORKER pair failed is a sample")
        print("COMPLETE current")
        return
    if case=="exit":
        print("COMPLETE current")
        sys.exit(17)
    proc = subprocess.Popen([sys.executable,"-u","-c","import os,time;print(os.getpid());time.sleep(70)"],
                            stdout=subprocess.PIPE,text=True)
    print("PIDS",os.getpid(),proc.pid,int(proc.stdout.readline()))
    prefix = "" if case=="line" else "test_example (test_visit_mysql.VisitMySQLTest.test_example) ... "
    print(prefix+"ABORT-WORKER pair failed",flush=True)
    time.sleep(70)


if __name__=="__main__":
    if len(sys.argv)==2:
        child(sys.argv[1])
    else:
        print(sys.version)
        baseline()
        for name in ("line","inline","ordinary","exit"):
            exercise(name)
