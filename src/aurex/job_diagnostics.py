"""Read-only qualification diagnostics. Never authorises a process or dispatch."""
import ctypes
from ctypes import wintypes
from pathlib import Path
from .inference.ownership import WindowsOwner, same_image

CAPACITY=64

class ProcessIdList(ctypes.Structure):
    _fields_=[("assigned",wintypes.DWORD),("listed",wintypes.DWORD),
              ("pids",ctypes.c_size_t*CAPACITY)]

def decode_pid_list(buf):
    a,n=int(buf.assigned),int(buf.listed)
    if not 0<=n<=CAPACITY or a<n:
        raise ValueError("Invalid Windows PID-list counts")
    ids=[int(buf.pids[i]) for i in range(n)]
    if any(not 0<p<2**32 for p in ids) or len(set(ids))!=n:
        raise ValueError("Invalid Windows PID-list identifiers")
    return {"assigned":a,"listed":n,"pids":ids,"complete":a==n}

def native_pid_snapshot(job):
    # Diagnostic only: fixed bounded allocation, no retries and no mutation.
    import win32job as j
    query=ctypes.WinDLL("kernel32",use_last_error=True).QueryInformationJobObject
    query.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,
                    ctypes.POINTER(wintypes.DWORD)]
    query.restype=wintypes.BOOL
    buf=ProcessIdList()
    returned=wintypes.DWORD()
    ok=query(int(job),j.JobObjectBasicProcessIdList,ctypes.byref(buf),
             ctypes.sizeof(buf),ctypes.byref(returned))
    if not ok:
        return {"error":ctypes.get_last_error(),"assigned":int(buf.assigned),
                "listed":int(buf.listed)}
    return {**decode_pid_list(buf),"returned_bytes":int(returned.value)}

def rejected_ids(owner,exc):
    # Read the original failing frame's already-computed set, not a new PID query.
    tb=exc.__traceback__
    while tb is not None:
        f=tb.tb_frame
        if f.f_code is WindowsOwner.members.__code__ and f.f_locals.get("self") is owner:
            ids=f.f_locals.get("ids")
            if type(ids) is set and all(type(x) is int for x in ids):
                return {"count":len(ids),"pids":sorted(ids)[:CAPACITY]}
        tb=tb.tb_next
    return None

def capture(owner,exc):
    """Capture only the private job, before existing fail-closed cleanup."""
    out={"rejected_snapshot":rejected_ids(owner,exc),"errors":[]}
    if owner.job is None or not owner.assigned:
        out["errors"].append("No assigned owned job")
        return out
    try:
        owner.lease.verify()
    except Exception as err:
        out["errors"].append("Lease: "+type(err).__name__)
        return out
    import win32job as j
    import win32api as a
    import psutil
    def observe(label,fn):
        try: out[label]=fn()
        except Exception as err: out["errors"].append(label+": "+type(err).__name__)
    observe("native_pid_list",lambda:native_pid_snapshot(owner.job))
    observe("accounting",lambda:{k:v for k,v in j.QueryInformationJobObject(
        owner.job,j.JobObjectBasicAccountingInformation).items()
        if k in ("TotalProcesses","ActiveProcesses","TotalTerminatedProcesses")})
    observe("limits",lambda:{k:v for k,v in j.QueryInformationJobObject(
        owner.job,j.JobObjectExtendedLimitInformation)["BasicLimitInformation"].items()
        if k in ("LimitFlags","ActiveProcessLimit")})
    # Recheck membership before and after reading a process image. Never inspect
    # command lines, environment, credentials or a process outside the owned job.
    ids=set((out.get("rejected_snapshot") or {}).get("pids",[]))
    ids.update(out.get("native_pid_list",{}).get("pids",[]))
    rows=[]
    for pid in sorted(ids)[:CAPACITY]:
        row={"pid":pid}
        try:
            if not 0<pid<2**32 or not owner._member(pid):
                row["membership"]="not_verified"
            else:
                p=psutil.Process(pid)
                birth=p.create_time()
                image=p.exe()
                if not owner._member(pid) or psutil.Process(pid).create_time()!=birth:
                    row["membership"]="changed"
                else:
                    row.update(membership="verified",image_name=Path(image).name,
                        same_model=same_image(image,owner.spec.executable),
                        same_system_console=same_image(image,Path(a.GetSystemDirectory())/"conhost.exe"))
        except Exception as err:
            row["inspection_error"]=type(err).__name__
        rows.append(row)
    out["processes"]=rows
    observe("native_pid_list_after",lambda:native_pid_snapshot(owner.job))
    return out
