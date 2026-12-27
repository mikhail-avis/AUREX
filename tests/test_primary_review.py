import json
import subprocess
import sys
from unittest.mock import patch

from aurex import core
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.venture_primary import select_primary
from test_venture_primary import MAX_AGE, NOW, TASK, candidate

class IndependentPrimaryChecks(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path=Path(t.name)/"hypotheses.sqlite"
        self.book=Experiments(Registry(self.path))

    def test_different_task_does_not_receive_existing_experiment(self):
        first=select_primary(self.book,TASK,[candidate(1,50)],now=NOW)
        other="b"*32
        got=select_primary(self.book,other,[candidate(2,80,task=other)],now=NOW)
        self.assertIsNone(got["experiment"],"Another task received the original experiment")
        self.assertEqual(got["status"],"busy")
        self.assertEqual(len(self.book.history(first["experiment"]["id"])),1)

    def test_restart_returns_same_primary_and_consistent_alternates(self):
        entries=[candidate(1,70),candidate(2,50)]
        one=select_primary(self.book,TASK,entries,now=NOW)
        reopened=Experiments(Registry(self.path))
        two=select_primary(reopened,TASK,entries,now=NOW)
        self.assertEqual(two["experiment"]["id"],one["experiment"]["id"])
        self.assertEqual(two["primary"],one["primary"])
        self.assertEqual(two["alternatives"],one["alternatives"])

    def test_unmatched_evidence_cannot_resume_active_primary(self):
        select_primary(self.book,TASK,[candidate(1,50)],now=NOW)
        got=select_primary(self.book,TASK,[candidate(1,90)],now=NOW)
        self.assertNotEqual(got["status"],"active","Changed observation must not be returned as the active primary")

    def test_changed_scenario_cannot_return_old_reservation(self):
        from test_venture_primary import INPUT
        first=select_primary(self.book,TASK,[candidate(1,50)],now=NOW)
        result=select_primary(self.book,TASK,[candidate(1,50,assumptions=INPUT|dict(minutes=30))],now=NOW)
        self.assertEqual((result["status"],result["experiment"]),("busy",None))
        self.assertEqual(self.book.recover()["id"],first["experiment"]["id"])

    def test_fresh_process_recovers_primary_and_alternate(self):
        entries = [candidate(1,70), candidate(2,50)]
        _store_leads(self.path, entries)
        first = select_primary(self.book,TASK,entries,now=NOW)
        second = _child(self.path)
        self.assertEqual(second,dict(status="active",primary=1,alternatives=[2],id=first["experiment"]["id"]))
        self.assertEqual(len(self.book.history(second["id"])),1)


    def test_interrupt_before_reserve_does_not_lose_inputs(self):
        entries = [candidate(1,70),candidate(2,50)]
        _store_leads(self.path, entries)
        with patch.object(type(self.book),"reserve",side_effect=RuntimeError("interrupted before reserve")):
            with self.assertRaisesRegex(RuntimeError,"interrupted before reserve"):
                select_primary(self.book,TASK,entries,now=NOW)
        self.assertIsNone(self.book.recover())
        second = _child(self.path)
        self.assertEqual((second["status"],second["primary"],second["alternatives"]),("reserved",1,[2]))
        self.assertEqual(_child(self.path)["id"],second["id"])
        self.assertEqual(len(self.book.history(second["id"])),1)


    def test_no_cross_task_or_expired_resume(self):
        entries = [candidate(1,70),candidate(2,50)]
        _store_leads(self.path, entries)
        first = select_primary(self.book,TASK,entries,now=NOW)
        foreign = select_primary(self.book,"c"*32,[],now=NOW)
        self.assertEqual((foreign["status"],foreign["alternatives"],foreign["experiment"]),("busy",[],None))
        stale = select_primary(self.book,TASK,[],now=NOW+MAX_AGE+1)
        self.assertEqual((stale["status"],stale["alternatives"],stale["experiment"]),("busy",[],None))
        self.assertEqual(len(self.book.history(first["experiment"]["id"])),1)


    def test_corrupt_checkpoint_fails_closed(self):
        from aurex.checkpoints import _checkpoint_saver
        from aurex.venture_primary import CHECKPOINT_PREFIX

        entries = [candidate(1,70),candidate(2,50)]
        store = _store_leads(self.path, entries)
        first = select_primary(self.book,TASK,entries,now=NOW)
        config = {"configurable": {"thread_id": CHECKPOINT_PREFIX + TASK, "checkpoint_ns": ""}}
        with _checkpoint_saver(self.path.with_name("workflow.sqlite"), store) as saver:
            saved = saver.get_tuple(config)
            saved.checkpoint["channel_values"]["primary_selection"]["digest"] = "0"*64
            saver.put(config,saved.checkpoint,saved.metadata,{"primary_selection":1})
        with self.assertRaisesRegex(core.Denied,"Invalid primary checkpoint"):
            select_primary(self.book,TASK,[],now=NOW)
        self.assertEqual(len(self.book.history(first["experiment"]["id"])),1)


def _child(path):
    # Never resend the candidate list. The second interpreter gets only task and path.
    code = """
from pathlib import Path
import json, sys
sys.path.insert(0, sys.argv[1])
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.venture_primary import select_primary
book = Experiments(Registry(Path(sys.argv[2])))
row = select_primary(book, sys.argv[3], [], now=int(sys.argv[4]))
print(json.dumps(dict(status=row['status'], primary=row['primary'],
    alternatives=row['alternatives'], id=row['experiment']['id'] if row['experiment'] else None)))
"""
    return json.loads(subprocess.check_output(
        [sys.executable, "-I", "-B", "-c", code, str(Path(core.__file__).resolve().parents[1]),
         str(path), TASK, str(NOW)], timeout=20))


def _store_leads(path, entries):
    store = core.Store(path.with_name("opportunities.sqlite"))
    leads = [dict(provider_id=e["observation"]["provider_id"], url=e["observation"]["url"],
                  advertised_aud_cents=e["observation"]["advertised_aud_cents"],
                  status="open", evidence_sha256=e["observation"]["lead_sha256"])
             for e in entries]
    store.ingest(leads, NOW, token=store.claim(NOW))
    return store
