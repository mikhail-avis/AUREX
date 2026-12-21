import unittest
from types import SimpleNamespace as S
from aurex.stability import gpu_rows, assess, WINDOW

class StabilityTests(unittest.TestCase):
    def test_gpu_scope_and_no_fabricated_zero(self):
        from aurex.stability import owned_instance
        self.assertTrue(owned_instance("pid_123_luid_0x00000000_0x0000aabb_phys_0",123))
        self.assertFalse(owned_instance("pid_1234_luid_0x00000000_0x0000aabb_phys_0",123))
        self.assertFalse(owned_instance("pid_123_other",123))
        mem={"pid_123_luid_0x00000000_0x0000aabb_phys_0":1000}
        eng={"pid_123_luid_0x00000000_0x0000aabb_phys_0_eng_0_engtype_Compute":20.0}
        adapter={"luid_0x00000000_0x0000aabb_phys_0":2000}
        x=gpu_rows(mem,eng,adapter,123)
        self.assertEqual(x["owned_dedicated_bytes"],1000)
        self.assertEqual(x["busiest_owned_engine_pct"],20.0)
        self.assertEqual(x["adapter_dedicated_bytes"],2000)
        for args in (({},eng,adapter),(mem,{},adapter),(mem,eng,{}),
                     (mem,{next(iter(eng)):float("nan")},adapter)):
            with self.assertRaises(RuntimeError): gpu_rows(*args,123)

    def samples(self):
        return [dict(t_s=i,available_ram_bytes=4*1024**3,pagefile_used_bytes=0,
                     resident_bytes=2*1024**3,owned_dedicated_bytes=3*1024**3,
                     adapter_dedicated_bytes=4*1024**3,busiest_owned_engine_pct=20.0,
                     adapters=["luid_fixture"]) for i in range(0,601,5)]

    def metrics(self):
        return {"nexus":{"completed":35,"rejected":0,"service_ns":350,"queued":2},
                "venture":{"completed":65,"rejected":0,"service_ns":650,"queued":2}}

    def test_full_window_and_fairness(self):
        self.assertEqual(WINDOW,600)
        result=assess(self.samples(),self.metrics(),600,True)
        self.assertTrue(all(result["checks"].values()))
        self.assertAlmostEqual(result["nexus_service_share"],0.35)

    def test_short_missing_or_idle_samples_fail(self):
        for samples,elapsed,contended in ((self.samples(),599,True),
                (self.samples()[::4],600,True),(self.samples(),600,False)):
            self.assertFalse(all(assess(samples,self.metrics(),elapsed,contended)["checks"].values()))
        rows=self.samples()
        for r in rows: r["busiest_owned_engine_pct"]=0
        self.assertFalse(assess(rows,self.metrics(),600,True)["checks"]["gpu_activity"])

    def test_resource_growth_and_unfairness_fail(self):
        rows=self.samples();rows[-1]["available_ram_bytes"]=1
        rows[-1]["pagefile_used_bytes"]=1024**3
        rows[-1]["resident_bytes"]+=1024**3
        rows[-1]["adapter_dedicated_bytes"]+=2*1024**3
        m=self.metrics();m["nexus"]["service_ns"]=900
        c=assess(rows,m,600,True)["checks"]
        for name in ("ram_headroom","pagefile_growth","rss_growth","vram_growth","allocation"):
            self.assertFalse(c[name],name)


    def test_native_stability_requires_explicit_approval(self):
        from unittest.mock import patch
        from aurex.stability import run
        with patch("aurex.stability.inventory") as inventory:
            with self.assertRaisesRegex(RuntimeError,"Explicit local stability approval"):
                run("unused","unused")
            inventory.assert_not_called()

    def test_real_windows_adapter_counter_contract(self):
        import sys
        if sys.platform!="win32":
            self.skipTest("Native Windows performance counters")
        import win32pdh as p
        _,instances=p.EnumObjectItems(None,None,"GPU Adapter Memory",p.PERF_DETAIL_WIZARD)
        self.assertTrue(instances,"No native GPU adapter counter")
        self.assertLessEqual(len(instances),512)
        q=p.OpenQuery()
        try:
            counters=[p.AddCounter(q,p.MakeCounterPath((None,"GPU Adapter Memory",name,None,0,"Dedicated Usage"))) for name in instances]
            p.CollectQueryData(q)
            for c in counters:
                value=p.GetFormattedCounterValue(c,p.PDH_FMT_LARGE)[1]
                self.assertIsInstance(value,int)
                self.assertGreaterEqual(value,0)
        finally:
            p.CloseQuery(q)
