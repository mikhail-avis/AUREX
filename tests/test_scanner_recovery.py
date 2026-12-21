"""Scanner claim fencing and process-bound recovery contracts."""
import tempfile
import unittest
from pathlib import Path
from aurex import core

class ScannerRecoveryTests(unittest.TestCase):
    def test_active_claim_cannot_be_replaced_after_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            token=store.claim(100)
            with self.assertRaises(core.Denied):
                store.claim(100+core.INTERVAL)
            store.failed(100,core.INTERVAL,"source_error",token=token)

    def test_stale_result_cannot_close_new_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            first=store.claim(100)
            store.failed(100,core.INTERVAL,"source_error",token=first)
            second=store.claim(100+core.INTERVAL)
            with self.assertRaises(core.Denied):
                store.ingest([],100,token=first)
            self.assertEqual(store.status()["last_status"],"started")
            store.ingest([],100+core.INTERVAL,token=second)

    def test_legacy_claim_remains_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            with store.db() as db:
                db.execute("UPDATE scan_state SET last_status='started'")
            with self.assertRaises(core.Denied):
                store.claim(10000)


    def interrupt(self,path,store):
        import subprocess, sys, textwrap
        from aurex import scanner_owner
        code=textwrap.dedent("""
        import sys, os
        from pathlib import Path
        sys.path.insert(0,sys.argv[1])
        from aurex.core import Store
        print(os.getpid(),Store(Path(sys.argv[2])).claim(100),flush=True)
        sys.stdin.readline()
        """)
        with subprocess.Popen([sys.executable,"-I","-B","-c",code,
                str(Path(core.__file__).resolve().parents[1]),str(path)],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                pid,token=child.stdout.readline().split()
                self.assertEqual(scanner_owner.identity(int(pid)),token.split(":",3)[3])
                self.assertTrue(token.startswith(f"started:{pid}:"))
                self.assertFalse(scanner_owner.abandoned(token))
                with self.assertRaises(core.Denied):
                    store.claim(2000)
            finally:
                child.stdin.close()
                child.wait(timeout=5)
            self.assertEqual(child.returncode,0)
        self.assertTrue(scanner_owner.abandoned(token))
        return token

    def test_native_exit_cooldown_race_and_stale_result(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"opportunities.sqlite"
            store=core.Store(path)
            token=self.interrupt(path,store)
            with self.assertRaises(core.Deferred):
                store.claim(101)
            self.assertEqual(store.status()["next_at"],100+core.INTERVAL)
            def compete(_):
                try:
                    return store.claim(2000)
                except core.Denied:
                    return None
            with ThreadPoolExecutor(4) as pool:
                winners=list(filter(None,pool.map(compete,range(4))))
            self.assertEqual(len(winners),1)
            with self.assertRaises(core.Denied):
                store.failed(2000,9999,"source_error",token=token)
            store.ingest([],2000,token=winners[0])

    def test_invalid_metadata_cannot_evict(self):
        from aurex import scanner_owner as owner
        from unittest.mock import patch
        token=owner.new_claim()
        prefix,born=token.rsplit(":",1)
        with patch.object(owner,"identity",return_value="absent"):
            for bad in ("bad","absent","2025-01-01T00:00:00+10:00","0",born+"x"):
                self.assertFalse(owner.abandoned(prefix+":"+bad))
        with patch.object(owner,"identity",return_value=None):
            self.assertFalse(owner.abandoned(token))
        with patch.object(owner,"identity",return_value=str(int(born)+1)):
            self.assertTrue(owner.abandoned(token))
        with patch.object(owner,"identity",return_value=str(int(born)-1)):
            self.assertFalse(owner.abandoned(token))

    def test_unknown_status_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            with store.db() as db:
                db.execute("UPDATE scan_state SET last_status='damaged'")
            with self.assertRaises(core.Denied):
                store.claim(2000)

    def test_native_exit_resumes_discovery_offline(self):
        from unittest.mock import patch
        from aurex.controller import Registry
        from aurex.experiments import Experiments
        from aurex.venture_loop import operational_step
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=core.Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            self.interrupt(store.path,store)
            with patch.object(core.httpx,"Client") as client:
                response=client.return_value.__enter__.return_value.stream.return_value.__enter__.return_value
                response.status_code=200
                response.headers={}
                response.iter_raw.return_value=[b'{"incomplete_results":false,"items":[]}']
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                self.assertEqual(store.status()["last_status"],"completed")
                client.assert_called_once()
