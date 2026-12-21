"""Windows process identity for scanner claims; never terminate a process."""
import os
import re
import uuid

def identity(pid):
    import win32api
    import win32process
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
        return win32process.GetProcessTimes(handle)["CreationTime"].isoformat()
    except (OSError,pywintypes.error):
        return None
    finally:
        handle.Close()

def new_claim():
    from .core import Denied
    pid=os.getpid()
    born=identity(pid)
    if not born or born=="absent":
        raise Denied("Scanner process identity unavailable")
    return f"started:{pid}:{uuid.uuid4().hex}:{born}"

def abandoned(value):
    if not isinstance(value,str):
        return False
    parts=value.split(":",3)
    if len(parts)!=4 or parts[0]!="started" or not re.fullmatch(r"[1-9][0-9]{0,9}",parts[1]) or not re.fullmatch(r"[a-f0-9]{32}",parts[2]) or not parts[3]:
        return False
    pid=int(parts[1])
    if pid>=2**32:
        return False
    observed=identity(pid)
    return observed is not None and observed!=parts[3]
