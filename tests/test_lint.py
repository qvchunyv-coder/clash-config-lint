import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clash_config_lint import lint, main  # noqa: E402

EXAMPLES = ROOT / "examples"


class LintTests(unittest.TestCase):
    def test_good_example_passes(self):
        text = (EXAMPLES / "good.yaml").read_text(encoding="utf-8")
        self.assertEqual(lint(text), [])
        self.assertEqual(main([str(EXAMPLES / "good.yaml")]), 0)

    def test_bad_example_is_flagged(self):
        text = (EXAMPLES / "bad.yaml").read_text(encoding="utf-8")
        findings = lint(text)
        codes = {f.code for f in findings}
        # duplicate proxy, duplicate group, missing port, port out of
        # range, unknown group member, unknown rule target,
        # MATCH not last
        self.assertTrue(
            {"CCL001", "CCL002", "CCL003", "CCL004",
             "CCL008", "CCL009", "CCL011"} <= codes)
        self.assertGreaterEqual(len(findings), 7)
        self.assertEqual(main([str(EXAMPLES / "bad.yaml")]), 1)

    def test_missing_path_is_usage_error(self):
        self.assertEqual(main(["/nonexistent/config.yaml"]), 2)

    def test_json_output(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "clash_config_lint.py"),
             str(EXAMPLES / "bad.yaml"), "--json"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["verdict"], "fail")
        self.assertGreaterEqual(len(payload["findings"]), 7)

    def test_empty_groups_and_missing_match(self):
        text = (
            "proxies:\n"
            "  - {name: N, type: ss, server: a.example.com, port: 8388}\n"
            "rules:\n"
            "  - DOMAIN-SUFFIX,example.org,DIRECT\n"
        )
        codes = {f.code for f in lint(text)}
        self.assertIn("CCL005", codes)  # no proxy-groups
        self.assertIn("CCL010", codes)  # no MATCH


if __name__ == "__main__":
    unittest.main()
