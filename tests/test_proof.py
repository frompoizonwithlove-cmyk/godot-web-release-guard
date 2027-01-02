"""Historical proof is paired, authentic and self-contained."""
import hashlib
import json
from pathlib import Path
import unittest

PROOF = Path(__file__).resolve().parents[1] / "docs" / "evidence" / "proof"


class ProofTests(unittest.TestCase):
    def test_paired_ci_reports_and_provenance(self):
        manifest = json.loads((PROOF / "provenance.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["source_run"].endswith("/53211284840"))
        for rel, expected in manifest["sha256"].items():
            self.assertEqual(hashlib.sha256((PROOF / rel).read_bytes()).hexdigest(), expected)
        positive = json.loads((PROOF / "native-migration" / "report.json").read_text())
        negative = json.loads((PROOF / "native-negative" / "report.json").read_text())
        self.assertTrue(positive["passed"])
        self.assertEqual(len(positive["steps"]), 21)
        self.assertFalse(negative["passed"])
        self.assertEqual(len(negative["steps"]), 15)
        self.assertEqual(negative["steps"][-1]["actual"]["saved_schema"], 1)
        self.assertEqual(negative["steps"][-1]["actual"]["saved_a_coins"], 2)
        self.assertEqual(negative["steps"][-1]["actual"]["saved_b_coins"], 1)
        self.assertFalse(negative["console_errors"] or negative["blocked_requests"] or negative["lifecycle_errors"])
        index = (PROOF / "index.html").read_text(encoding="utf-8")
        for rel in (*manifest["sha256"], "provenance.json"):
            self.assertIn(f'href="{rel}"', index)
