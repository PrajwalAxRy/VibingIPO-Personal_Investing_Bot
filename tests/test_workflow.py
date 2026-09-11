from __future__ import annotations

import unittest
from pathlib import Path

WORKFLOW = (
    Path(__file__).parents[1] / ".github" / "workflows" / "ipo-monitor.yml"
).read_text(encoding="utf-8")


class WorkflowTests(unittest.TestCase):
    def test_has_every_required_weekday_attempt_and_no_later_cron(self) -> None:
        cron_lines = [
            line.strip()
            for line in WORKFLOW.splitlines()
            if line.strip().startswith("- cron:")
        ]

        self.assertEqual(
            [
                '- cron: "0,10,20,30,40,50 9 * * 1-5"',
                '- cron: "0 10 * * 1-5"',
            ],
            cron_lines,
        )

    def test_uses_least_token_permissions_and_persists_marker(self) -> None:
        self.assertIn("permissions:\n  contents: read\n  actions: read", WORKFLOW)
        self.assertIn("GITHUB_TOKEN: ${{ github.token }}", WORKFLOW)
        self.assertIn("uses: actions/upload-artifact@v7", WORKFLOW)
        self.assertIn("retention-days: 90", WORKFLOW)
        self.assertIn("if-no-files-found: error", WORKFLOW)
        self.assertNotIn("actions: write", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
