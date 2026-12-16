import json
import os
import subprocess
import sys
import tempfile
import unittest

from jsonschema import validate

ROOT = os.path.dirname(os.path.dirname(__file__))

class AgentTests(unittest.TestCase):
    def run_cli(self, scene, request):
        with tempfile.TemporaryDirectory() as directory:
            output = os.path.join(directory, "result.json")
            process = subprocess.run(
                [sys.executable, os.path.join(ROOT, "run.py"), "--scene", scene, "--request", request, "--out", output],
                cwd=ROOT,
                env={**os.environ, "LLM_PROVIDER": "stub"},
                capture_output=True,
                text=True
            )
            self.assertEqual(process.returncode, 0, process.stderr)
            with open(output, encoding="utf-8") as handle:
                return json.load(handle)

    def test_success_and_rejected_direct_path(self):
        result = self.run_cli("datasets/case_a.json", "Find three routes and recommend the shortest.")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["routes"]), 3)
        self.assertTrue(result.get("rejected_routes"))
        self.assertEqual(result["routes"][0]["rank"], 1)
        with open(os.path.join(ROOT, "schema/result.schema.json"), encoding="utf-8") as handle:
            validate(result, json.load(handle))

    def test_case_c_infeasible(self):
        result = self.run_cli("datasets/case_c.json", "Find a route.")
        self.assertEqual(result["status"], "infeasible")
        self.assertEqual(result["shortfall"]["kind"], "proven")

    def test_malformed_scene(self):
        with tempfile.TemporaryDirectory() as directory:
            bad = os.path.join(directory, "bad.json")
            output = os.path.join(directory, "result.json")
            with open(bad, "w", encoding="utf-8") as handle:
                handle.write("{bad")
            process = subprocess.run(
                [sys.executable, os.path.join(ROOT, "run.py"), "--scene", bad, "--request", "go", "--out", output],
                cwd=ROOT, capture_output=True, text=True
            )
            self.assertEqual(process.returncode, 0, process.stderr)
            with open(output, encoding="utf-8") as handle:
                result = json.load(handle)
            self.assertEqual(result["status"], "error")
            self.assertEqual(result["error"]["code"], "MALFORMED_INPUT")

    def test_simulated_tool_failure_bounded(self):
        result = self.run_cli("datasets/case_a.json", "simulate tool failure")
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"]["code"], "TOOL_FAILURE")
        self.assertEqual(result["attempts"], 0)

if __name__ == "__main__":
    unittest.main()
