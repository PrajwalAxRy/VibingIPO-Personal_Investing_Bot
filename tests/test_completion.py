from __future__ import annotations

import json
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest.mock import patch

from ipo_monitor.completion import (
    FileCompletionStore,
    GitHubArtifactCompletionStore,
    artifact_name,
    completion_store_from_environment,
)
from ipo_monitor.errors import CompletionStoreError, ConfigurationError


class FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self.body = json.dumps(payload).encode("utf-8")

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, limit: int) -> bytes:
        return self.body


class CompletionStoreTests(unittest.TestCase):
    def test_file_store_marks_only_requested_day_and_rolls_over(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            store = FileCompletionStore(Path(temporary_directory))
            first_day = date(2026, 9, 11)
            next_day = date(2026, 9, 12)

            marker = store.mark_complete(first_day)

            self.assertTrue(store.is_complete(first_day))
            self.assertFalse(store.is_complete(next_day))
            self.assertEqual(first_day.isoformat(), json.loads(marker.read_text())["completed_day"])

    @patch("ipo_monitor.completion.urllib.request.urlopen")
    def test_github_store_finds_exact_unexpired_daily_artifact(self, urlopen_mock) -> None:
        day = date(2026, 9, 11)
        urlopen_mock.return_value = FakeResponse(
            {
                "artifacts": [
                    {"name": artifact_name(day), "expired": False},
                    {"name": artifact_name(date(2026, 9, 10)), "expired": False},
                ]
            }
        )
        store = GitHubArtifactCompletionStore("token", "owner/repository")

        self.assertTrue(store.is_complete(day))
        request = urlopen_mock.call_args.args[0]
        self.assertIn("name=vibingipo-daily-complete-2026-09-11", request.full_url)
        self.assertEqual("Bearer token", request.headers["Authorization"])

    @patch("ipo_monitor.completion.urllib.request.urlopen")
    def test_github_store_ignores_expired_artifact(self, urlopen_mock) -> None:
        day = date(2026, 9, 11)
        urlopen_mock.return_value = FakeResponse(
            {"artifacts": [{"name": artifact_name(day), "expired": True}]}
        )

        self.assertFalse(
            GitHubArtifactCompletionStore("token", "owner/repository").is_complete(day)
        )

    @patch("ipo_monitor.completion.urllib.request.urlopen")
    def test_github_lookup_failure_is_not_treated_as_incomplete(self, urlopen_mock) -> None:
        urlopen_mock.side_effect = urllib.error.URLError("offline")

        with self.assertRaisesRegex(CompletionStoreError, "lookup failed"):
            GitHubArtifactCompletionStore("token", "owner/repository").is_complete(
                date(2026, 9, 11)
            )

    def test_actions_environment_requires_token_and_repository(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "GITHUB_TOKEN"):
            completion_store_from_environment({"GITHUB_ACTIONS": "true"})


if __name__ == "__main__":
    unittest.main()
