from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .errors import SourceUnavailableError, TelegramError

USER_AGENT = "VibingIPO-Personal-Investing-Bot/1.0 (+GitHub-Actions)"
MAX_SOURCE_BYTES = 5_000_000


def fetch_text(url: str, source: str, *, accept: str = "text/html") -> str:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if "chittorgarh" in url:
        headers["Referer"] = "https://www.chittorgarh.com/"
    if "webnodejs.chittorgarh.com" in url:
        headers["Origin"] = "https://www.chittorgarh.com"
    request = urllib.request.Request(
        url,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.status
            content_type = response.headers.get_content_type()
            body = response.read(MAX_SOURCE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise SourceUnavailableError(source, f"HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        detail = type(reason or exc).__name__
        raise SourceUnavailableError(source, f"network error ({detail})") from None
    if status != 200:
        raise SourceUnavailableError(source, f"HTTP {status}")
    if len(body) > MAX_SOURCE_BYTES:
        raise SourceUnavailableError(source, "response exceeded the 5 MB safety limit")
    if accept == "application/json" and content_type != "application/json":
        raise SourceUnavailableError(
            source,
            f"expected JSON but received {content_type!r} (possibly blocked)",
        )
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        raise SourceUnavailableError(source, "response was not valid UTF-8") from None


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    endpoint = f"https://api.telegram.org/bot{urllib.parse.quote(token, safe=':')}/sendMessage"
    payload = json.dumps(
        {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    ).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.status
            body = response.read(100_000)
    except urllib.error.HTTPError as exc:
        raise TelegramError(f"Telegram API returned HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        raise TelegramError(f"Telegram network error ({type(reason or exc).__name__})") from None
    if status != 200:
        raise TelegramError(f"Telegram API returned HTTP {status}")
    try:
        result = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise TelegramError("Telegram API returned an invalid response") from None
    if result.get("ok") is not True:
        raise TelegramError("Telegram API rejected the message")
