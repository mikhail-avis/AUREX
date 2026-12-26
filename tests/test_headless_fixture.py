"""Native offline browser qualification. Never use a desktop profile or network service."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aurex import headless_fixture as headless
from aurex.core import Denied


class HeadlessTests(unittest.TestCase):
    def test_changed_assets_block_launch(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(headless, "ROOT", Path(tmp)), \
                patch.object(headless.subprocess, "Popen") as popen:
            with self.assertRaises(Denied):
                headless.qualify()
            popen.assert_not_called()

    def test_no_caller_navigation_or_profile(self):
        with self.assertRaises(TypeError):
            headless.qualify(url="https://outside.invalid")
        with self.assertRaises(TypeError):
            headless.qualify(profile="default")

    def test_progress_rename_retries_a_windows_sharing_error(self):
        error = PermissionError("progress file still open")
        error.winerror = 5
        with patch.object(headless.Path, "write_text"), \
                patch.object(headless.os, "replace", side_effect=[error, None]) as replace, \
                patch.object(headless.time, "sleep"):
            headless._phase("verified")
        self.assertEqual(replace.call_count, 2)

    def test_browser_log_is_directed_to_disposable_workspace(self):
        class StopBeforeLaunch(Exception):
            pass
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(headless.subprocess, "Popen", side_effect=StopBeforeLaunch) as popen:
                with self.assertRaises(StopBeforeLaunch):
                    headless._run(folder)
            self.assertEqual(popen.call_args.kwargs["env"].get("CHROME_LOG_FILE"),
                             str(folder / "chromium-debug.log"))

    def test_native_isolation_and_owned_interruption(self):
        result = headless.qualify()
        with self.subTest(phase=result["phase"]):
            self.assertEqual(result["phase"], "verified")
        self.assertTrue(result["isolated"])
        self.assertTrue(result["authenticated"])
        self.assertTrue(result["blocked"])
        self.assertTrue(result["interrupted"])
        self.assertTrue(result["removed"])
        self.assertEqual(result["remaining"], 0)
        self.assertGreaterEqual(result["processes"], 3)
        self.assertLessEqual(result["processes"], headless.MAX_PROCESSES)
        self.assertGreater(result["peak_bytes"], 0)
        self.assertLessEqual(result["peak_bytes"], headless.MAX_MEMORY)
        self.assertGreater(result["startup_ms"], 0)
        self.assertLessEqual(result["startup_ms"], headless.TIMEOUT*1000)
        self.assertEqual(set(result), {"phase", "isolated", "authenticated", "blocked",
                                       "interrupted", "removed", "remaining", "processes",
                                       "peak_bytes", "startup_ms"})
