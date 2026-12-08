"""
Keeps the computer from going to sleep while a job runs (a long job left overnight would otherwise pause when the computer sleeps). The screen can still turn off, and closing a laptop's lid or picking Sleep still puts it to sleep. Panelyze closing (or crashing) ends it too.
"""

import os
import subprocess
import sys
import threading

# SetThreadExecutionState's flags (Windows): stay on until told otherwise, and don't sleep.
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001

# What keeps it awake now: a thread on Windows, a "caffeinate" process on a Mac. None when nothing does.
_awake_thread = None
_stop_event = None
_caffeinate = None
_lock = threading.Lock()


def set_thread_execution_state(flags):
    import ctypes

    return ctypes.windll.kernel32.SetThreadExecutionState(flags)  # type: ignore[attr-defined]


def start_caffeinate():
    # "-i": no idle sleep. "-w": it ends by itself when Panelyze does (also after a crash).
    return subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])


def _hold_windows_awake(stop_event):
    # Windows ties the request to the thread that made it (it ends with that thread), so it's made by this thread, which waits until the job is done. The job's own threads come and go.
    set_thread_execution_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    stop_event.wait()
    set_thread_execution_state(ES_CONTINUOUS)


def start_keeping_awake():
    global _awake_thread, _stop_event, _caffeinate
    with _lock:
        if sys.platform == "win32":
            if _awake_thread:
                return
            _stop_event = threading.Event()
            _awake_thread = threading.Thread(
                target=_hold_windows_awake, args=(_stop_event,), daemon=True
            )
            _awake_thread.start()
        elif sys.platform == "darwin":
            if _caffeinate:
                return
            try:
                _caffeinate = start_caffeinate()
            except OSError as error:
                print(f"Couldn't keep the computer awake: {error}")


def stop_keeping_awake():
    global _awake_thread, _stop_event, _caffeinate
    with _lock:
        if _awake_thread and _stop_event:
            _stop_event.set()
            _awake_thread.join(timeout=5)
            _awake_thread = _stop_event = None
        if _caffeinate:
            _caffeinate.terminate()
            _caffeinate = None
