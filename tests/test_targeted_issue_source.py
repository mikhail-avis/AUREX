import json
import unittest
from unittest.mock import patch

import httpx
from aurex import core
from aurex import targeted_research as research
from aurex.targeted_issue_source import collect, MAX_BYTES

ISSUE = dict(id=101, number=42, html_url="https://github.com/example/work/issues/42",
             state="open", title="Example AUD 50", labels=[{"name": "bounty"}])
TARGET = research.prepare("a"*32, core.parse_leads({"incomplete_results": False, "items": [ISSUE]})[0])

class IssueSourceTests(unittest.TestCase):
    def request(self, *args, **kwargs):
        def reply(request):
            self.sent.append(request)
            return httpx.Response(*args, stream=httpx.ByteStream(kwargs.pop("content", b"")), **kwargs)
        self.sent = []
        return httpx.MockTransport(reply)

    def test_one_fixed_read_and_matching_observation(self):
        row = collect(TARGET, transport=self.request(200, content=json.dumps(ISSUE).encode()))
        self.assertEqual([(r.method, str(r.url)) for r in self.sent],
                         [("GET", "https://api.github.com/repos/example/work/issues/42")])
        self.assertFalse(row["executable"])
        self.assertIsNone(row["actual_profit_cents"])

    def test_no_fallback_to_network(self):
        with self.assertRaises(core.Denied):
            collect(TARGET, transport=None)

    def test_denied_or_invalid_never_invokes_transport(self):
        transport = self.request(200)
        with patch.object(core, "authorize", return_value=False), self.assertRaises(core.Denied):
            collect(TARGET, transport=transport)
        self.assertEqual(self.sent, [])
        with self.assertRaises(ValueError):
            collect(None, transport=transport)
        self.assertEqual(self.sent, [])

    def test_redirect_denied_and_no_retry(self):
        with self.assertRaises(core.SourceError):
            collect(TARGET, transport=self.request(302, headers={"Location":"https://example.invalid/"}))
        self.assertEqual(len(self.sent), 1)

    def test_throttle_is_deferred(self):
        with self.assertRaises(core.Deferred) as cm:
            collect(TARGET, transport=self.request(429, headers={"Retry-After":"1234"}))
        self.assertEqual(cm.exception.seconds, 1234)
        self.assertEqual(len(self.sent), 1)

    def test_malformed_oversized_and_wrong_issue_are_rejected(self):
        for content in (b"not-json", b" "* (MAX_BYTES+1), json.dumps(dict(ISSUE,id=102)).encode()):
            with self.subTest(size=len(content)), self.assertRaises(core.SourceError):
                collect(TARGET, transport=self.request(200, content=content))
