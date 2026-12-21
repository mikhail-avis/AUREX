import unittest
from unittest.mock import Mock,patch
import httpx
from aurex.native_recovery import FaultTransport, IDLE_FAULT, RESTART_FAULT, await_idle

class RecoveryQualificationTests(unittest.TestCase):
    def test_timeout_scoped_to_two_designated_requests(self):
        from aurex.inference.kobold import BASE
        inner=Mock()
        inner.handle_request.return_value=httpx.Response(200,json={})
        t=FaultTransport(inner)
        def req(key):
            return httpx.Request("POST",BASE+"/api/v1/generate",json={"genkey":key},
                extensions={"timeout":{"read":180.0,"connect":3.0,"write":180.0,"pool":180.0}})
        normal=req("calibration-example")
        t.handle_request(normal)
        self.assertEqual(normal.extensions["timeout"]["read"],180.0)
        with self.assertRaises(RuntimeError): t.handle_request(normal)
        for key in (IDLE_FAULT,RESTART_FAULT):
            r=req(key)
            inner.handle_request.side_effect=httpx.ReadTimeout("fixture")
            with self.assertRaises(httpx.ReadTimeout): t.handle_request(r)
            self.assertEqual(r.extensions["timeout"]["read"],1.0)
            self.assertEqual(r.extensions["timeout"]["connect"],3.0)
            self.assertIn(key,t.timed_out)
            with self.assertRaises(RuntimeError): t.handle_request(req(key))
        self.assertEqual(inner.handle_request.call_count,3)
        t.close()
        inner.close.assert_called_once()

    def test_transport_refuses_other_origin(self):
        inner=Mock();t=FaultTransport(inner)
        with self.assertRaises(RuntimeError):
            t.handle_request(httpx.Request("GET","http://127.0.0.1:5018/api/extra/perf"))
        inner.handle_request.assert_not_called()

    def test_read_timeout_not_confused_with_connect_failure(self):
        from aurex.inference.kobold import BASE
        inner=Mock()
        inner.handle_request.side_effect=httpx.ConnectTimeout("fixture")
        t=FaultTransport(inner)
        r=httpx.Request("POST",BASE+"/api/v1/generate",json={"genkey":IDLE_FAULT},extensions={"timeout":{"read":180.0}})
        with self.assertRaises(httpx.ConnectTimeout): t.handle_request(r)
        self.assertNotIn(IDLE_FAULT,t.timed_out)

    def test_idle_requires_exact_counter_and_stable_observations(self):
        from aurex.inference.kobold import Perf
        owner=Mock();client=Mock()
        client.perf.side_effect=[Perf(False,0,10,1,1),Perf(True,0,11,1,1),Perf(True,0,11,1,1)]
        with patch("aurex.native_recovery.time.sleep"):
            got=await_idle(owner,client,10)
        self.assertEqual(got.generations,11)
        self.assertEqual(client.perf.call_count,3)

    def test_extra_generations_fail_closed(self):
        from aurex.inference.kobold import Perf
        client=Mock();client.perf.return_value=Perf(True,0,12,1,1)
        with self.assertRaisesRegex(RuntimeError,"Unexpected generation count"):
            await_idle(Mock(),client,10)

    def test_explicit_approval_before_inventory(self):
        from aurex.native_recovery import run
        with patch("aurex.native_recovery.inventory") as inv:
            with self.assertRaisesRegex(RuntimeError,"Explicit local recovery approval"):
                run("unused","unused")
            inv.assert_not_called()


    def test_idle_without_native_completion_is_not_recovery_proof(self):
        from aurex.inference.kobold import Perf
        client=Mock();client.perf.return_value=Perf(True,0,10,1,1)
        with patch("aurex.native_recovery.time.monotonic",side_effect=[0,1,91]),patch("aurex.native_recovery.time.sleep"):
            with self.assertRaisesRegex(RuntimeError,"stable idle completion"):
                await_idle(Mock(),client,10)

    def test_durable_quarantine_blocks_queued_request_without_native_dispatch(self):
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace as S
        from aurex.native_recovery import fault
        from aurex.inference.recovery import Journal
        with tempfile.TemporaryDirectory() as tmp:
            j=Journal(Path(tmp)/"state.sqlite")
            owner=Mock();owner.session="owned"
            broker=Mock();broker.calibration=None
            transport=S(sent=[],timed_out=set())
            client=Mock();client.perf.return_value=S(generations=7)
            def interrupt():
                j.begin(IDLE_FAULT,owner.session)
                transport.sent.append(IDLE_FAULT)
                transport.timed_out.add(IDLE_FAULT)
                j.quarantine("fixture")
                return S(ident=IDLE_FAULT,status="quarantined",text=None)
            broker.run_next.side_effect=[None,None]
            broker.run_next.side_effect=lambda: interrupt() if broker.run_next.call_count==1 else None
            self.assertEqual(fault(owner,broker,client,transport,j,IDLE_FAULT,"held"),7)
            self.assertEqual(j.state()["phase"],"quarantined")
            self.assertEqual(broker.submit.call_count,2)
            self.assertEqual(transport.sent,[IDLE_FAULT])
