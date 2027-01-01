import json
from pathlib import Path
import tempfile
import unittest

from tools.ci_action import child_path, prepare


class CIActionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        fixture = self.root / "fixture"
        fixture.mkdir()
        (fixture / "build").mkdir()
        (fixture / "scenario.json").write_text(json.dumps({"builds":{"v1":"build"}}))
        self.env = {"GITHUB_WORKSPACE":str(self.root),"RG_SCENARIO":"fixture/scenario.json",
                    "RG_OUTPUT":"reports/run","RG_VIEWPORT":"844x390","RG_TOUCH":"true",
                    "RG_TIMEOUT":"1000","RG_SETTLE":"500","RG_LINUX_DEPS":"false"}

    def test_prepares_local_scenario_and_literal_arguments(self):
        root, output, cli, linux_deps = prepare(self.env)
        self.assertEqual(root, self.root)
        self.assertEqual(output, self.root / "reports" / "run")
        self.assertIn("--touch", cli)
        self.assertIn("844x390", cli)
        self.assertFalse(linux_deps)

    def test_refuses_paths_outside_workspace_or_metadata(self):
        for value in (".", "..", "../outside", ".git/config", ".GIT/config", "\nfile", str(self.root / "fixture")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                child_path(self.root, value, "input")

    def test_refuses_existing_or_served_output(self):
        for output in ("fixture/build/report", "fixture"):
            with self.subTest(output=output), self.assertRaises(ValueError):
                prepare(dict(self.env, RG_OUTPUT=output))

    def test_strict_migration_option_in_action(self):
        _, _, cli, _ = prepare(dict(self.env, RG_STRICT="true"))
        self.assertIn("--strict-migration", cli)
        with self.assertRaises(ValueError):
            prepare(dict(self.env, RG_STRICT="maybe"))

    def test_invalid_boolean_rejected(self):
        with self.assertRaises(ValueError):
            prepare(dict(self.env, RG_TOUCH="maybe"))
