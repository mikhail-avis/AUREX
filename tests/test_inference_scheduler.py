import unittest
from aurex.inference.scheduler import Scheduler, Request, QueueRejected

class SchedulerTests(unittest.TestCase):
    def test_malformed_unicode_rejected_without_admission(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "scheduler.sqlite"
            queue = Scheduler(state_path=state)
            queued = Request("existing", "venture", "fixture", 8)
            queue.put(queued)
            before = queue.metrics()
            before_file = state.read_bytes()
            for prompt in (chr(0xD800), chr(0xDC00), "left" + chr(0xD800) + "right"):
                with self.subTest(prompt=ascii(prompt)):
                    with self.assertRaises(QueueRejected):
                        queue.put(Request("malformed", "nexus", prompt, 8))
                    self.assertEqual(queue.metrics(), before)
                    self.assertEqual(state.read_bytes(), before_file)
            self.assertEqual(Scheduler(state_path=state).take(), queued)

    def test_unicode_prompt_limit_counts_utf8_bytes(self):
        queue = Scheduler()
        limit = 262_144
        at_limit = "é" * (limit // 2)
        oversized = at_limit + "a"
        self.assertLess(len(oversized), limit)
        request = Request("unicode", "nexus", at_limit, 8)
        queue.put(request)
        before = queue.metrics()
        with self.assertRaises(QueueRejected):
            queue.put(Request("too-large", "nexus", oversized, 8))
        self.assertEqual(queue.metrics(), before)
        self.assertEqual(queue.take().prompt, at_limit)

    def test_weighted_measured_service(self):
        s=Scheduler(capacity=150)
        for i in range(100):
            s.put(Request("n"+str(i),"nexus","fixture",8)) if i<50 else None
            s.put(Request("v"+str(i),"venture","fixture",8))
        for i in range(100):
            r=s.take()
            s.complete(r,1_000_000,10,8)
        self.assertEqual(s.metrics()["nexus"]["completed"],35)
        self.assertEqual(s.metrics()["venture"]["completed"],65)

    def test_sustained_critical_respects_weighted_service(self):
        queue = Scheduler(capacity=200)
        for i in range(100):
            queue.put(Request(f"n{i}", "nexus", "fixture", 8, critical=True))
            queue.put(Request(f"v{i}", "venture", "fixture", 8))

        for _ in range(100):
            queue.complete(queue.take(), 1_000_000, 10, 8)

        metrics = queue.metrics()
        for swarm in ("nexus", "venture"):
            self.assertGreater(metrics[swarm]["queued"], 0)
            self.assertGreater(metrics[swarm]["service_ns"], 0)
        nexus_ns = metrics["nexus"]["service_ns"]
        self.assertEqual(nexus_ns + metrics["venture"]["service_ns"], 100_000_000)
        self.assertGreaterEqual(nexus_ns, 33_000_000)
        self.assertLessEqual(nexus_ns, 37_000_000)

    def test_critical_nexus_catch_up_respects_cap_after_long_venture_service(self):
        dispatches = 96
        queue = Scheduler(capacity=2 * (dispatches + 1))
        for i in range(dispatches + 1):
            queue.put(Request(f"n{i}", "nexus", "fixture", 8, critical=True))
            queue.put(Request(f"v{i}", "venture", "fixture", 8))

        # Two 1 ms critical jobs per 13 ms Venture job allow a 2/15 share.
        duration_ns = {"nexus": 1_000_000, "venture": 13_000_000}
        order = []
        for _ in range(dispatches):
            request = queue.take()
            if request.swarm == "nexus":
                self.assertTrue(request.critical)
            order.append(request.swarm)
            queue.complete(request, duration_ns[request.swarm], 10, 8)

        self.assertEqual(order[:3], ["nexus", "nexus", "venture"])
        self.assertFalse(any(order[i:i + 3] == ["nexus"] * 3
                             for i in range(len(order) - 2)),
                         "Venture must get a turn after two critical Nexus jobs")
        metrics = queue.metrics()
        for swarm, duration in duration_ns.items():
            self.assertGreater(metrics[swarm]["queued"], 0)
            self.assertEqual(metrics[swarm]["service_ns"], duration * order.count(swarm))
        total_ns = sum(metrics[swarm]["service_ns"] for swarm in duration_ns)
        self.assertAlmostEqual(metrics["nexus"]["service_ns"] / total_ns, 2 / 15)

    def test_work_conserving_no_idle_debt(self):
        s=Scheduler()
        for i in range(10):
            s.put(Request("n"+str(i),"nexus","fixture",8))
            r=s.take();s.complete(r,100,1,1)
        s.put(Request("v","venture","fixture",8))
        self.assertEqual(s.take().swarm,"venture")

    def test_critical_priority_bounded(self):
        s=Scheduler()
        for i in range(4): s.put(Request("n"+str(i),"nexus","fixture",8,critical=True))
        s.put(Request("v","venture","fixture",8))
        sequence=[]
        for _ in range(3):
            r=s.take();sequence.append(r.swarm);s.complete(r,100,1,1)
        self.assertEqual(sequence,["nexus","nexus","venture"])

    def test_bounds_and_duplicate(self):
        s=Scheduler(capacity=1)
        r=Request("a","nexus","fixture",8)
        s.put(r)
        with self.assertRaises(QueueRejected): s.put(r)
        with self.assertRaises(QueueRejected): s.put(Request("b","venture","fixture",8))
        with self.assertRaises(QueueRejected): Request("c","venture","fixture",8,critical=True)
        self.assertEqual(s.take(),r)
        with self.assertRaises(QueueRejected): s.take()

    def test_critical_work_cannot_starve_normal_nexus(self):
        s=Scheduler()
        s.put(Request("normal","nexus","fixture",8))
        for i in range(5): s.put(Request("urgent"+str(i),"nexus","fixture",8,True))
        order=[]
        for _ in range(3):
            r=s.take();order.append(r.ident);s.complete(r,10,1,1)
        self.assertEqual(order[-1],"normal")

    def test_persistent_pending_survives_restart(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            request=Request("restart-nexus","nexus","fixture",8)
            first=Scheduler(state_path=path)
            first.put(request)
            second=Scheduler(state_path=path)
            self.assertEqual(second.take(),request)

    def test_persistent_duplicate_pending_rejected_after_restart(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            request=Request("duplicate-venture","venture","fixture",8)
            Scheduler(state_path=path).put(request)
            second=Scheduler(state_path=path)
            with self.assertRaises(QueueRejected):
                second.put(request)
            self.assertEqual(second.take(),request)

    def test_persistent_completed_identity_rejected_after_restart(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            request=Request("completed-nexus","nexus","fixture",8)
            first=Scheduler(state_path=path)
            first.put(request)
            first.complete(first.take(),100,1,1)
            second=Scheduler(state_path=path)
            with self.assertRaises(QueueRejected):
                second.put(request)
            self.assertEqual(second.metrics()["nexus"]["completed"],1)

    def test_persistent_concurrent_claim_is_exclusive(self):
        import tempfile
        from pathlib import Path
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            a,b=Scheduler(state_path=path),Scheduler(state_path=path)
            request=Request("exclusive","nexus","fixture",8)
            a.put(request)
            barrier=Barrier(2)
            def claim(s):
                barrier.wait(timeout=5)
                try:
                    return s.take()
                except QueueRejected:
                    return None
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(claim,(a,b)))
            self.assertEqual(results.count(request),1)
            self.assertEqual(results.count(None),1)

    def test_persistent_interrupted_claim_not_replayed(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            first=Scheduler(state_path=path)
            request=Request("interrupted","venture","fixture",8)
            first.put(request)
            first.take()
            second=Scheduler(state_path=path)
            with self.assertRaises(QueueRejected):
                second.take()
            with self.assertRaises(QueueRejected):
                second.complete(request,100,1,1)

    def test_persistent_invalid_accounting_rejected(self):
        import tempfile
        import sqlite3
        import json
        from contextlib import closing
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            Scheduler(state_path=path)
            with closing(sqlite3.connect(path)) as db, db:
                raw=db.execute("SELECT payload FROM scheduler_fixture_v1").fetchone()[0]
                value=json.loads(raw)
                value["data"]["nexus"]["completed"]=-1
                db.execute("UPDATE scheduler_fixture_v1 SET payload=?",(json.dumps(value),))
            with self.assertRaises(QueueRejected):
                Scheduler(state_path=path)

    def test_persistent_duplicate_completion_rejected(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            first=Scheduler(state_path=path)
            request=Request("once","venture","fixture",8)
            first.put(request)
            first.complete(first.take(),100,1,1)
            with self.assertRaises(QueueRejected):
                first.complete(request,100,1,1)
            self.assertEqual(Scheduler(state_path=path).metrics()["venture"]["service_ns"],100)

    def test_persistent_invalid_state_rejected(self):
        import tempfile
        import sqlite3
        import json
        from contextlib import closing
        from pathlib import Path
        mutations=(
            lambda v: v.update(contended=1),
            lambda v: v["debt"].update(nexus=-1),
            lambda v: v.update(critical_streak=-1),
            lambda v: v.update(finished=["ghost"]),
            lambda v: v["queues"]["venture"].append(
                [dict(ident="wrong",swarm="nexus",prompt="fixture",output=8,critical=False),0]),
            lambda v: v.update(capacity=True),
            lambda v: v["queues"]["nexus"].extend(
                [[dict(ident="same",swarm="nexus",prompt="fixture",output=8,critical=False),0]]*2),
        )
        for mutate in mutations:
            with self.subTest(mutation=mutations.index(mutate)):
                with tempfile.TemporaryDirectory() as tmp:
                    path=Path(tmp)/"scheduler.sqlite"
                    Scheduler(state_path=path)
                    with closing(sqlite3.connect(path)) as db, db:
                        value=json.loads(db.execute("SELECT payload FROM scheduler_fixture_v1").fetchone()[0])
                        mutate(value)
                        raw=json.dumps(value)
                        db.execute("UPDATE scheduler_fixture_v1 SET payload=?",(raw,))
                    with self.assertRaises(QueueRejected):
                        Scheduler(state_path=path)
                    with closing(sqlite3.connect(path)) as db:
                        self.assertEqual(db.execute("SELECT payload FROM scheduler_fixture_v1").fetchone()[0],raw)

    def test_persistent_identity_budget_fails_closed(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            s=Scheduler(state_path=path,history_limit=2)
            for ident in ("one","two"):
                s.put(Request(ident,"venture","fixture",8))
                s.complete(s.take(),100,1,1)
            reopened=Scheduler(state_path=path,history_limit=2)
            for ident in ("one","three"):
                with self.assertRaises(QueueRejected):
                    reopened.put(Request(ident,"venture","fixture",8))
            self.assertEqual(reopened.metrics()["venture"]["completed"],2)
            with self.assertRaises(QueueRejected):
                Scheduler(state_path=path,history_limit=1)

    def test_persistent_identity_budget_reserves_pending_slots(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            s=Scheduler(state_path=path,history_limit=2)
            s.put(Request("one","nexus","fixture",8))
            s.put(Request("two","venture","fixture",8))
            with self.assertRaises(QueueRejected):
                s.put(Request("three","venture","fixture",8))
            for _ in range(2):
                s.complete(s.take(),100,1,1)
            self.assertEqual(sum(d["completed"] for d in s.metrics().values()),2)

    def test_persistent_payload_limit(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"scheduler.sqlite"
            s=Scheduler(state_path=path,payload_limit=4096)
            first=Request("first","nexus","a"*2000,8)
            s.put(first)
            with self.assertRaises(QueueRejected):
                s.put(Request("second","venture","b"*2000,8))
            reopened=Scheduler(state_path=path,payload_limit=4096)
            self.assertEqual(reopened.take(),first)
            reopened.complete(first,100,1,1)
            reopened.put(Request("second","venture","b"*2000,8))

    def test_persistent_invalid_completion_status(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            s=Scheduler(state_path=Path(tmp)/"scheduler.sqlite")
            s.put(Request("status","nexus","fixture",8))
            request=s.take()
            with self.assertRaises(QueueRejected):
                s.complete(request,100,1,1,success="false")
            s.complete(request,100,1,1,success=False)
            self.assertEqual(s.metrics()["nexus"]["rejected"],1)

    def test_persistent_missing_request_fields_rejected(self):
        import tempfile
        import sqlite3
        import json
        from contextlib import closing
        from pathlib import Path
        for active in (False, True):
            with self.subTest(active=active), tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"scheduler.sqlite"
                s=Scheduler(state_path=path)
                s.put(Request("strict","nexus","fixture",8))
                if active:
                    s.take()
                with closing(sqlite3.connect(path)) as db, db:
                    value=json.loads(db.execute("SELECT payload FROM scheduler_fixture_v1").fetchone()[0])
                    entry=value["active"] if active else value["queues"]["nexus"][0]
                    del entry[0]["critical"]
                    raw=json.dumps(value)
                    db.execute("UPDATE scheduler_fixture_v1 SET payload=?",(raw,))
                with self.assertRaises(QueueRejected):
                    Scheduler(state_path=path)
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(db.execute("SELECT payload FROM scheduler_fixture_v1").fetchone()[0],raw)


    def test_bounded_scheduler_benchmark(self):
        """Offline comparative timing; no model, network or operational state."""
        import tempfile
        import time
        import json
        from pathlib import Path
        results={}
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("memory","sqlite"):
                samples=[]
                for repeat in range(3):
                    path=Path(tmp)/("bench-"+str(repeat)+".sqlite") if mode=="sqlite" else None
                    q=Scheduler(capacity=100,state_path=path)
                    start=time.perf_counter_ns()
                    for i in range(50):
                        for swarm in ("nexus","venture"):
                            q.put(Request(swarm+str(i),swarm,"fixture",8))
                    latencies=[]
                    seen=set()
                    for i in range(60):
                        before=time.perf_counter_ns()
                        req=q.take()
                        self.assertNotIn(req.ident,seen)
                        seen.add(req.ident)
                        q.complete(req,100,1,1)
                        latencies.append(time.perf_counter_ns()-before)
                    if path is not None:
                        q=Scheduler(capacity=100,state_path=path)
                    metrics=q.metrics()
                    self.assertEqual(metrics["nexus"]["completed"],21)
                    self.assertEqual(metrics["venture"]["completed"],39)
                    self.assertEqual(sum(v["queued"] for v in metrics.values()),40)
                    samples.append(dict(elapsed_ns=time.perf_counter_ns()-start,
                        median_dispatch_ns=sorted(latencies)[30],
                        p95_dispatch_ns=sorted(latencies)[56]))
                results[mode]=samples
        print("AUREX_SCHEDULER_BENCHMARK "+json.dumps(results,sort_keys=True),flush=True)
