import io
import unittest
from tools.smoke import run_suite


class SmokeContractTests(unittest.TestCase):
    def make_suite(self, outcome):
        class BrowserTests(unittest.TestCase):
            def test_browser(self):
                if outcome == "skip":
                    self.skipTest("synthetic skip")
                if outcome == "fail":
                    self.fail("synthetic failure")
        return unittest.TestSuite([BrowserTests("test_browser")])

    def test_requires_executed_browser_tests(self):
        for outcome, expected in (("pass", 0), ("skip", 1), ("fail", 1)):
            with self.subTest(outcome=outcome):
                self.assertEqual(run_suite(self.make_suite(outcome), stream=io.StringIO()), expected)

    def test_rejects_empty_or_core_only_suites(self):
        class CoreOnly(unittest.TestCase):
            def test_core(self):
                pass
        for suite in (unittest.TestSuite(), unittest.TestSuite([CoreOnly("test_core")])):
            self.assertEqual(run_suite(suite, stream=io.StringIO()), 1)
