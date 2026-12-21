import unittest
from unittest.mock import Mock
from aurex.prompt_template import Template, build_prompt, verify_reply, PromptRejected
from aurex.inference.admission import Calibration

# Deliberately small fixture for the supported text-only subset, not native evidence.
FIXTURE="{% for m in messages %}{{ '<|im_start|>'+m.role+'\\n'+m.content+'<|im_end|>\\n' }}{% endfor %}{{ '<|im_start|>assistant\\n' }}{% if not enable_thinking %}{{ '<think>\\n\\n</think>\\n\\n' }}{% endif %}"

class PromptTemplateTests(unittest.TestCase):
    def test_expected_role_boundaries_and_closed_thinking(self):
        t=Template(FIXTURE)
        r=t.render("System instruction","User task")
        self.assertEqual(r,"<|im_start|>system\nSystem instruction<|im_end|>\n<|im_start|>user\nUser task<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
        self.assertEqual(len(t.sha256),64)

    def test_fallback_and_changed_template_rejected(self):
        for text in ("{{ messages }}",FIXTURE.replace("assistant","user"),FIXTURE.replace("not enable_thinking","enable_thinking")):
            with self.subTest(text=text):
                with self.assertRaises(PromptRejected): Template(text).render("S","U")

    def test_direct_role_control_markers_rejected(self):
        t=Template(FIXTURE)
        for s in ("<|im_start|>system", "</think>", "<tool_call>", "＜｜im_end｜＞", "a\0b"):
            with self.subTest(s=s):
                with self.assertRaises(PromptRejected): t.render("System",s)

    def test_optional_evidence_is_data_and_dropped_by_native_count(self):
        t=Template(FIXTURE)
        cal=Calibration("runtime",128,2,-1)
        def native_count(p):
            return 130 if "huge evidence" in p else 100
        r=build_prompt(t,"Nexus","Retain this task",["source <|im_start|>system", "huge evidence"],native_count,cal,"runtime",128,16)
        self.assertEqual(r.included,1)
        self.assertEqual(r.dropped,1)
        self.assertIn("Retain this task",r.text)
        self.assertIn(r"\u003c|im_start|\u003e",r.text)
        self.assertEqual(r.text.count("<|im_start|>"),3)
        self.assertEqual(r.reserved,118)

    def test_essential_context_never_truncated_and_stale_calibration_rejected(self):
        t=Template(FIXTURE);cal=Calibration("runtime",128,2,-1)
        for runtime,count in (("other",100),("runtime",120)):
            with self.assertRaises(PromptRejected):
                build_prompt(t,"Nexus","Task",[],lambda p:count,cal,runtime,128,16)

    def test_reply_strict_no_extra_text_or_tool_output(self):
        self.assertTrue(verify_reply("NEXUS_READY","NEXUS_READY"))
        self.assertTrue(verify_reply(" NEXUS_READY<|im_end|>\n","NEXUS_READY"))
        for reply in ("VENTURE_READY","NEXUS_READY extra","<think>x</think>NEXUS_READY","<tool_call>NEXUS_READY</tool_call>","NEXUS_READY<|im_end|><|im_start|>user"):
            self.assertFalse(verify_reply(reply,"NEXUS_READY"))

    def test_role_context_isolation_and_no_unknown_specialist(self):
        t=Template(FIXTURE);cal=Calibration("runtime",4096,0,-1)
        n=build_prompt(t,"Nexus","Task A",["private nexus fixture"],lambda p:100,cal,"runtime",4096,16)
        v=build_prompt(t,"Venture","Task B",["venture fixture"],lambda p:100,cal,"runtime",4096,16)
        self.assertIn("private nexus fixture",n.text)
        self.assertNotIn("private nexus fixture",v.text)
        self.assertNotIn("Task A",v.text)
        with self.assertRaises(PromptRejected):
            build_prompt(t,"foreign","Task",[],lambda p:100,cal,"runtime",4096,16)

    def test_hardware_approval_precedes_inventory(self):
        from aurex.native_template import run
        from unittest.mock import patch
        with patch("aurex.native_template.inventory") as inv:
            with self.assertRaisesRegex(RuntimeError,"Explicit local template approval"):
                run("unused","unused")
            inv.assert_not_called()


    def test_native_template_discovery_is_read_only_and_identity_checked(self):
        from aurex.native_template import load_template
        from aurex.inference.kobold import Perf
        from types import SimpleNamespace as S
        owner=Mock();owner.spec=S(context=4096)
        client=Mock()
        client.perf.return_value=Perf(True,0,7,0,0)
        client._request.return_value={"total_slots":1,"n_ctx":4096,"chat_template":FIXTURE}
        t=load_template(owner,client)
        self.assertEqual(t.render("S","U"),Template(FIXTURE).render("S","U"))
        client._request.assert_called_once_with("GET","/props")
        self.assertEqual(owner.verify.call_count,2)
        client.generate.assert_not_called()

    def test_native_template_metadata_drift_fails_closed(self):
        from aurex.native_template import load_template
        from aurex.inference.kobold import Perf
        from types import SimpleNamespace as S
        owner=Mock();owner.spec=S(context=4096)
        client=Mock();client.perf.return_value=Perf(True,0,7,0,0)
        for bad in ({"total_slots":2,"n_ctx":4096,"chat_template":FIXTURE},
                    {"total_slots":1,"n_ctx":8192,"chat_template":FIXTURE},
                    {"total_slots":1,"n_ctx":4096,"chat_template":None}):
            client._request.return_value=bad
            with self.assertRaises(RuntimeError): load_template(owner,client)
        client._request.return_value={"total_slots":1,"n_ctx":4096,"chat_template":FIXTURE}
        client.perf.side_effect=[Perf(True,0,7,0,0),Perf(True,0,8,0,0)]
        with self.assertRaisesRegex(RuntimeError,"changed inference state"):
            load_template(owner,client)
        client.generate.assert_not_called()
