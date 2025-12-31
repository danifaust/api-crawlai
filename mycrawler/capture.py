from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, Response

from .config import ApiCaptureSettings, RedactionSettings
from .storage import append_jsonl
from .utils import (
    detect_json_bytes,
    ensure_directory,
    is_same_origin,
    is_json_like,
    normalize_path,
    redact_headers,
    stable_json_dumps,
)


@dataclass
class CaptureContext:
    out_dir: Path
    origin: str
    api_capture: ApiCaptureSettings
    redaction: RedactionSettings
    logger: logging.Logger

    def __post_init__(self) -> None:
        ensure_directory(self.out_dir / "raw" / "payloads")
        ensure_directory(self.out_dir / "raw")

    def attach(self, page: Page) -> None:
        page.on("response", lambda response: self._handle_response(response, page))

    def _handle_response(self, response: Response, page: Page) -> None:
        try:
            request = response.request
            resource_type = request.resource_type
            if resource_type not in {"xhr", "fetch"}:
                return

            url = response.url
            if self.api_capture.url_allow_regex:
                if not re.search(self.api_capture.url_allow_regex, url):
                    return

            if self.api_capture.same_origin and not is_same_origin(url, self.origin):
                return

            body = response.body()
            content_type = response.headers.get("content-type")
            if not is_json_like(body, content_type):
                return

            json_candidate = detect_json_bytes(body, content_type)

            payload_file = None
            parsed_ok = False
            if json_candidate.parsed_ok:
                parsed_ok = True
                payload_file = self._store_json_payload(body, json_candidate.parsed)
            elif self.api_capture.save_non_json:
                payload_file = self._store_binary_payload(body)

            record = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "page_url": _best_effort_page_url(response, page),
                "method": request.method,
                "url": url,
                "normalized_path": normalize_path(url),
                "status": response.status,
                "request_headers": redact_headers(
                    request.headers, self.redaction.header_names
                ),
                "response_headers": redact_headers(
                    response.headers, self.redaction.header_names
                ),
                "payload_file": payload_file,
                "parsed_ok": parsed_ok,
                "body_size_bytes": len(body),
            }
            append_jsonl(self.out_dir / "raw" / "index.jsonl", record)
        except Exception as exc:  # noqa: BLE001
            self.logger.warning(
                "Capture failed",
                extra={
                    "extra": {
                        "error": type(exc).__name__,
                        "message": str(exc),
                    }
                },
            )

    def _store_json_payload(self, body: bytes, parsed: Any) -> str:
        digest = hashlib.sha256(body).hexdigest()[:16]
        relative = Path("raw") / "payloads" / f"{digest}.json"
        path = self.out_dir / relative
        ensure_directory(path.parent)
        path.write_text(stable_json_dumps(parsed), encoding="utf-8")
        return str(relative)

    def _store_binary_payload(self, body: bytes) -> str:
        digest = hashlib.sha256(body).hexdigest()[:16]
        relative = Path("raw") / "payloads" / f"{digest}.bin"
        path = self.out_dir / relative
        ensure_directory(path.parent)
        path.write_bytes(body)
        return str(relative)


def _best_effort_page_url(response: Response, page: Page) -> str:
    try:
        return response.frame.url
    except Exception:  # noqa: BLE001
        return page.url
