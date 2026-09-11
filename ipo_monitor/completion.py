from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Mapping, Protocol

from .errors import CompletionStoreError, ConfigurationError

ARTIFACT_PREFIX = "vibingipo-daily-complete"
DEFAULT_MARKER_DIRECTORY = Path(".vibingipo-completion")


class CompletionStore(Protocol):
    def is_complete(self, day: date) -> bool: ...

    def mark_complete(self, day: date) -> Path: ...


def artifact_name(day: date) -> str:
    return f"{ARTIFACT_PREFIX}-{day.isoformat()}"


class FileCompletionStore:
    def __init__(self, directory: Path = DEFAULT_MARKER_DIRECTORY) -> None:
        self.directory = directory

    def marker_path(self, day: date) -> Path:
        return self.directory / f"{day.isoformat()}.json"

    def is_complete(self, day: date) -> bool:
        return self.marker_path(day).is_file()

    def mark_complete(self, day: date) -> Path:
        marker = self.marker_path(day)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps(
                {
                    "artifact": artifact_name(day),
                    "completed_day": day.isoformat(),
                    "recorded_at": datetime.now(timezone.utc).isoformat(),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        return marker


class GitHubArtifactCompletionStore(FileCompletionStore):
    def __init__(
        self,
        token: str,
        repository: str,
        *,
        api_url: str = "https://api.github.com",
        directory: Path = DEFAULT_MARKER_DIRECTORY,
    ) -> None:
        super().__init__(directory)
        self.token = token
        self.repository = repository
        self.api_url = api_url.rstrip("/")

    def is_complete(self, day: date) -> bool:
        name = artifact_name(day)
        query = urllib.parse.urlencode({"name": name, "per_page": 100})
        url = f"{self.api_url}/repos/{self.repository}/actions/artifacts?{query}"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "VibingIPO-Personal-Investing-Bot/1.0 (+GitHub-Actions)",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read(1_000_001)
        except urllib.error.HTTPError as exc:
            raise CompletionStoreError(
                f"GitHub completion lookup returned HTTP {exc.code}"
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", None)
            raise CompletionStoreError(
                "GitHub completion lookup failed "
                f"({type(reason or exc).__name__})"
            ) from None
        if len(body) > 1_000_000:
            raise CompletionStoreError("GitHub completion lookup response was too large")
        try:
            payload = json.loads(body)
            artifacts = payload["artifacts"]
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError):
            raise CompletionStoreError(
                "GitHub completion lookup returned an invalid response"
            ) from None
        if not isinstance(artifacts, list):
            raise CompletionStoreError(
                "GitHub completion lookup returned an invalid artifact list"
            )
        return any(
            isinstance(artifact, dict)
            and artifact.get("name") == name
            and artifact.get("expired") is False
            for artifact in artifacts
        )


def completion_store_from_environment(
    environ: Mapping[str, str] | None = None,
) -> CompletionStore:
    values = os.environ if environ is None else environ
    directory = Path(values.get("VIBINGIPO_COMPLETION_DIR", DEFAULT_MARKER_DIRECTORY))
    if values.get("GITHUB_ACTIONS") != "true":
        return FileCompletionStore(directory)

    token = values.get("GITHUB_TOKEN", "").strip()
    repository = values.get("GITHUB_REPOSITORY", "").strip()
    missing = [
        name
        for name, value in (("GITHUB_TOKEN", token), ("GITHUB_REPOSITORY", repository))
        if not value
    ]
    if missing:
        raise ConfigurationError(
            "Missing required GitHub Actions variable(s): " + ", ".join(missing)
        )
    return GitHubArtifactCompletionStore(
        token,
        repository,
        api_url=values.get("GITHUB_API_URL", "https://api.github.com"),
        directory=directory,
    )
