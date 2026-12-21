"""Native Windows GPU metrics and sustained-workload acceptance rules."""
import math
import re
import threading
import time

WINDOW = 600
MIB = 1024**2
GIB = 1024**3
INSTANCE = re.compile(r"pid_(\d+)_(luid_0x[0-9a-f]+_0x[0-9a-f]+_phys_\d+)(?:_eng_\d+_engtype_[\w]+)?$", re.I)

def owned_instance(name, pid):
    match = INSTANCE.fullmatch(name)
    return bool(match and int(match[1]) == pid)

def gpu_rows(memory, engines, adapters, pid):
    mem = {INSTANCE.fullmatch(k)[2].lower(): v for k,v in memory.items() if owned_instance(k,pid)}
    eng = {k:v for k,v in engines.items() if owned_instance(k,pid)}
    dev = {k.lower():v for k,v in adapters.items()}
    if not mem or not eng or not set(mem) <= set(dev):
        raise RuntimeError("Owned GPU counters unavailable")
    if any(type(v) not in (int,float) or not math.isfinite(v) or v < 0
           for v in [*mem.values(), *eng.values(), *(dev[k] for k in mem)]):
        raise RuntimeError("Invalid GPU counter value")
    if any(v > 100 for v in eng.values()):
        raise RuntimeError("GPU engine percentage out of range")
    if not {INSTANCE.fullmatch(k)[2].lower() for k in eng} <= set(mem):
        raise RuntimeError("GPU engine and memory adapter mismatch")
    return {"owned_dedicated_bytes":int(sum(mem.values())),
            "adapter_dedicated_bytes":int(sum(dev[k] for k in mem)),
            "busiest_owned_engine_pct":max(eng.values()), "adapters":sorted(mem)}

def assess(rows, metrics, elapsed, contended):
    times = [r["t_s"] for r in rows]
    gap = max([times[0], max(0,elapsed-times[-1]), *(b-a for a,b in zip(times,times[1:]))]) if rows else None
    n,v = metrics["nexus"],metrics["venture"]
    total = n["service_ns"] + v["service_ns"]
    share = n["service_ns"]/total if total else None
    def peak(key): return max((r[key] for r in rows), default=None)
    def growth(key): return peak(key)-rows[0][key] if rows else None
    checks = {
        "duration":elapsed >= WINDOW,
        "sample_coverage":bool(len(rows)>=60 and gap is not None and gap<=15 and times[0]>=0 and all(b>=a for a,b in zip(times,times[1:]))),
        "contention":contended is True,
        "allocation":share is not None and .25<=share<=.45 and min(n["completed"],v["completed"])>=10,
        "no_rejections":n["rejected"]==v["rejected"]==0,
        "ram_headroom":bool(rows and min(r["available_ram_bytes"] for r in rows)>=GIB),
        "pagefile_growth":bool(rows and growth("pagefile_used_bytes")<=512*MIB),
        "rss_growth":bool(rows and growth("resident_bytes")<=512*MIB),
        "vram_growth":bool(rows and growth("adapter_dedicated_bytes")<=GIB),
        "gpu_activity":bool(rows and peak("owned_dedicated_bytes")>0 and peak("busiest_owned_engine_pct")>0),
        "adapter_consistency":bool(rows and all(r["adapters"]==rows[0]["adapters"] for r in rows))
    }
    return {"checks":checks,"nexus_service_share":share,"sample_count":len(rows),"max_sample_gap_s":gap,
            "min_available_ram_bytes":min((r["available_ram_bytes"] for r in rows),default=None),
            "peak_owned_dedicated_bytes":peak("owned_dedicated_bytes"),
            "peak_adapter_dedicated_bytes":peak("adapter_dedicated_bytes"),
            "peak_owned_engine_pct":peak("busiest_owned_engine_pct"),
            "pagefile_peak_growth_bytes":growth("pagefile_used_bytes"),"rss_peak_growth_bytes":growth("resident_bytes"),
            "adapter_vram_peak_growth_bytes":growth("adapter_dedicated_bytes")}

def gpu_sample(pid):
    import win32pdh as p
    q = p.OpenQuery()
    groups = {}
    try:
        for label,obj,counter in (("mem","GPU Process Memory","Dedicated Usage"),
                                  ("eng","GPU Engine","Utilization Percentage"),
                                  ("adapter","GPU Adapter Memory","Dedicated Usage")):
            _,instances = p.EnumObjectItems(None,None,obj,p.PERF_DETAIL_WIZARD)
            selected = [name for name in instances if label=="adapter" or owned_instance(name,pid)]
            if not selected or len(selected)>512 or len(selected)!=len(set(selected)):
                raise RuntimeError("GPU counter instances absent or ambiguous")
            groups[label] = {name:p.AddCounter(q,p.MakeCounterPath((None,obj,name,None,0,counter))) for name in selected}
        p.CollectQueryData(q)
        time.sleep(1)
        p.CollectQueryData(q)
        values = {label:{name:p.GetFormattedCounterValue(h,p.PDH_FMT_DOUBLE if label=="eng" else p.PDH_FMT_LARGE)[1]
                         for name,h in handles.items()} for label,handles in groups.items()}
        return gpu_rows(values["mem"],values["eng"],values["adapter"],pid)
    finally:
        p.CloseQuery(q)

class Sampler:
    def __init__(self, owner):
        import psutil
        owner.verify()
        self.pid = owner.server_pid
        self.ids = owner.members()
        self.birth = {pid:psutil.Process(pid).create_time() for pid in self.ids}
        self.rows = []
        self.error = None
        self.done = threading.Event()
        self.thread = None

    def sample(self):
        import psutil
        def rss():
            total=0
            for pid,birth in self.birth.items():
                p=psutil.Process(pid)
                if p.create_time()!=birth:
                    raise RuntimeError("Sample process identity changed")
                total+=p.memory_info().rss
            return total
        resident=rss()
        gpu=gpu_sample(self.pid)
        rss()
        return {"available_ram_bytes":psutil.virtual_memory().available,
                "pagefile_used_bytes":psutil.swap_memory().used,"resident_bytes":resident,**gpu}

    def start(self,start):
        def loop():
            try:
                while not self.done.is_set():
                    row=self.sample()
                    row["t_s"]=round(time.monotonic()-start,3)
                    if self.done.is_set():
                        break
                    self.rows.append(row)
                    if row["available_ram_bytes"]<GIB:
                        raise RuntimeError("Low RAM during workload")
                    self.done.wait(4)
            except Exception as exc:
                self.error=type(exc).__name__
                if isinstance(exc,RuntimeError):
                    self.error+=": "+str(exc)[:120]
                self.done.set()
        self.thread=threading.Thread(target=loop,daemon=True,name="aurex-resource-sampler")
        self.thread.start()

    def stop(self):
        self.done.set()
        if self.thread is not None:
            self.thread.join(10)
            if self.thread.is_alive():
                raise RuntimeError("Resource sampler did not stop")
