"""Windows process identity for scanner claims; never terminate a process."""
import os
import re
import uuid

def identity(pid):
    import win32api
    import ctypes as c
    import pywintypes
    try:
        handle=win32api.OpenProcess(0x101000,False,pid)
    except pywintypes.error as exc:
        if exc.winerror==87 and pid>0:
            return "absent"
        return None
    try:
        import win32event
        status=win32event.WaitForSingleObject(handle,0)
        if status==0:
            return "absent"
        if status!=258:
            return None
        # Raw Windows FILETIME avoids timezone changes and datetime rounding.
        times = [c.c_uint64() for _ in range(4)]
        get_times = c.WinDLL("kernel32").GetProcessTimes
        get_times.argtypes = [c.c_void_p] + [c.POINTER(c.c_uint64)] * 4
        if not get_times(int(handle), *(c.byref(t) for t in times)):
            return None
        return str(times[0].value)
    except (OSError,pywintypes.error):
        return None
    finally:
        handle.Close()

def valid_time(value):
    import time
    return (type(value) is str and re.fullmatch(r"[1-9][0-9]{17}", value)
            and 116444736000000000 <= int(value) <= 116444736000000000 + time.time_ns() // 100)

def new_claim():
    from .core import Denied
    pid = os.getpid()
    born = identity(pid)
    if not valid_time(born):
        raise Denied("Scanner process identity unavailable")
    return f"started:{pid}:{uuid.uuid4().hex}:{born}"

def parse(value):
    if type(value) is not str or len(value) > 70:
        return None
    match = re.fullmatch(r"started:([1-9][0-9]{0,9}):[a-f0-9]{12}4[a-f0-9]{3}[89ab][a-f0-9]{15}:([0-9]{18})", value)
    if match and int(match[1]) < 2**32 and valid_time(match[2]):
        return int(match[1]), match[2]

def abandoned(value):
    claim = parse(value)
    if not claim:
        return False
    pid, born = claim
    try:
        observed = identity(pid)
    except (OverflowError, OSError, ValueError):
        return False
    return observed == "absent" or bool(valid_time(observed) and int(observed) > int(born))
