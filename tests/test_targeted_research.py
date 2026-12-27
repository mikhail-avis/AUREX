import unittest
from copy import deepcopy
from aurex import core
from aurex import targeted_research as research

URL="https://github.com/example/work/issues/42"
BODY=dict(id=101,number=42,html_url=URL,state="open",title="Example AUD 50",
          labels=[{"name":"bounty"}])
LEAD=core.parse_leads({"incomplete_results":False,"items":[BODY]})[0]
TASK="1"*32

class TargetedResearchTests(unittest.TestCase):
    def setUp(self):
        self.subject=research.prepare(TASK,LEAD)

    def test_exact_issue_yields_advisory_observation(self):
        row=research.observe(self.subject,BODY)
        self.assertEqual((row["task_id"],row["url"],row["provider_id"]),(TASK,URL,101))
        self.assertEqual(row["advertised_aud_cents"],5000)
        self.assertFalse(row["executable"])
        self.assertIsNone(row["actual_profit_cents"])
        self.assertEqual(row["reward_status"],"advertised_unverified")

    def test_general_scan_even_with_match_is_not_targeted(self):
        with self.assertRaises(core.SourceError):
            research.observe(self.subject,{"incomplete_results":False,"items":[BODY]})

    def test_wrong_issue_even_with_same_number_and_valid_url_is_refused(self):
        for field,value in (("id",102),("html_url",URL.replace("example","other")),("number",43)):
            with self.subTest(field=field), self.assertRaises(core.SourceError):
                research.observe(self.subject,dict(BODY,**{field:value}))

    def test_closed_pull_request_or_unlabelled_cannot_qualify(self):
        for change in (dict(state="closed"),dict(pull_request={}),dict(labels=[])):
            with self.subTest(change=change), self.assertRaises(core.SourceError):
                research.observe(self.subject,BODY|change)

    def test_each_task_binds_its_own_evidence(self):
        first=research.observe(self.subject,BODY)
        second=research.observe(research.prepare("2"*32,LEAD),BODY)
        self.assertNotEqual(first["receipt_sha256"],second["receipt_sha256"])
        changed=dict(BODY,title="Example")
        row=research.observe(self.subject,changed)
        self.assertEqual(row["reward_status"],"unknown")
        self.assertIsNone(row["advertised_aud_cents"])
        self.assertNotEqual(row["receipt_sha256"],first["receipt_sha256"])

    def test_tampered_source_and_invalid_task_refused(self):
        with self.assertRaises(ValueError):
            research.prepare(TASK,dict(LEAD,provider_id=102))
        with self.assertRaises(ValueError):
            research.prepare("not-a-reservation",LEAD)

    def test_inputs_unchanged_by_observation(self):
        lead,body=deepcopy(LEAD),deepcopy(BODY)
        research.observe(research.prepare(TASK,lead),body)
        self.assertEqual((lead,body),(LEAD,BODY))

    def test_refuses_malformed_or_oversized_labels(self):
        for labels in (None,[{"name":"bounty"}]*101):
            with self.subTest(labels=labels),self.assertRaises(core.SourceError):
                research.observe(self.subject,dict(BODY,labels=labels))
