from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlparse


REDACTED_VALUE = "***REDACTED***"


@dataclass(frozen=True)
class JsonCandidate:
    parsed_ok: bool
    parsed: Any | None


def setup_logging(verbose: bool) -> logging.Logger:
    logger = logging.getLogger("mycrawler")
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    return logger


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
            "level": record.levelname.lower(),
            "message": record.getMessage(),
        }
        extra = getattr(record, "extra", None)
        if isinstance(extra, dict):
            base.update(extra)
        return json.dumps(base, sort_keys=True)


def normalize_path(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path or "/"
    segments = [seg for seg in path.split("/") if seg]
    normalized: list[str] = []
    for segment in segments:
        if _is_int_segment(segment):
            normalized.append("{id}")
        elif _is_uuid_segment(segment):
            normalized.append("{uuid}")
        else:
            normalized.append(segment)
    return "/" + "/".join(normalized)


def _is_int_segment(segment: str) -> bool:
    return bool(re.fullmatch(r"\d+", segment))


def _is_uuid_segment(segment: str) -> bool:
    value = segment.strip("{}")
    return bool(
        re.fullmatch(
            r"[0-9a-fA-F]{8}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{4}-"
            r"[0-9a-fA-F]{12}",
            value,
        )
    )


def redact_headers(
    headers: Mapping[str, str], redact_names: Iterable[str]
) -> dict[str, str]:
    redact_set = {name.lower() for name in redact_names}
    redacted: dict[str, str] = {}
    for key, value in sorted(headers.items(), key=lambda item: item[0].lower()):
        if key.lower() in redact_set:
            redacted[key] = REDACTED_VALUE
        else:
            redacted[key] = value
    return redacted


def detect_json_bytes(body: bytes, content_type: str | None) -> JsonCandidate:
    if is_json_like(body, content_type):
        parsed = _try_parse_json(body)
        return parsed
    return JsonCandidate(parsed_ok=False, parsed=None)


def is_json_like(body: bytes, content_type: str | None) -> bool:
    if content_type and "json" in content_type.lower():
        return True
    stripped = body.lstrip()
    return stripped.startswith(b\"{\") or stripped.startswith(b\"[\")


def _try_parse_json(body: bytes) -> JsonCandidate:
    try:
        parsed = json.loads(body.decode("utf-8"))
        return JsonCandidate(parsed_ok=True, parsed=parsed)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonCandidate(parsed_ok=False, parsed=None)


def is_same_origin(url: str, origin: str) -> bool:
    target = urlparse(url)
    origin_parsed = urlparse(origin)
    return (
        target.scheme == origin_parsed.scheme
        and target.netloc == origin_parsed.netloc
    )


def safe_filename(value: str, max_len: int = 120) -> str:
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")
    if not sanitized:
        sanitized = "value"
    return sanitized[:max_len]


def sanitize_html(html: str) -> str:
    no_scripts = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.S)
    return re.sub(r"\S{201,}", "<REDACTED>", no_scripts)


def ensure_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def stable_json_dumps(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2)


def normalize_url(url: str) -> str:
    parsed = urlparse(url)
    fragment_free = parsed._replace(fragment="")
    return fragment_free.geturl()
