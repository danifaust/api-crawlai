from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable

from playwright.sync_api import sync_playwright

from .capture import _best_effort_page_url
from .config import ProfileConfig
from .diagnostics import write_diagnostics
from .login_replay import perform_login
from .storage import append_jsonl, read_json
from .catalog import build_catalog
from .utils import (
    detect_json_bytes,
    redact_headers,
    safe_filename,
    setup_logging,
    stable_json_dumps,
)


def fetch_by_primary_key(
    profile_path: Path,
    username: str,
    password: str,
    out_dir: Path,
    verbose: bool,
) -> None:
    logger = setup_logging(verbose)
    profile_data = read_json(profile_path)
    profile = ProfileConfig.from_dict(profile_data)

    keys_path = out_dir / "catalog" / "keys.json"
    if not keys_path.exists():
        logger.warning("keys.json not found; run catalog first")
        return

    keys_data = read_json(keys_path)
    candidate_fields = [item["field"] for item in keys_data.get("keys", [])[:3]]
    if not candidate_fields:
        logger.warning("No key candidates found")
        return

    candidate_values = _collect_candidate_values(
        out_dir / "raw" / "index.jsonl", out_dir, candidate_fields
    )
    if not candidate_values:
        logger.warning("No candidate values found")
        return

    endpoints = _load_endpoints(out_dir)
    target_endpoints = [
        endpoint
        for endpoint in endpoints
        if "{id}" in endpoint["normalized_path"] or "{uuid}" in endpoint["normalized_path"]
    ]

    if not target_endpoints:
        logger.warning("No endpoints with placeholders found")
        return

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()
        try:
            page.goto(profile.site.get("homepage", ""), wait_until="domcontentloaded")
            perform_login(page, profile_data, username, password, verbose)

            last_request_time = [0.0]
            for endpoint in target_endpoints:
                for value in candidate_values:
                    url = _build_url(profile.site.get("origin", ""), endpoint, value)
                    if not url:
                        continue
                    _rate_limit(last_request_time)
                    _fetch_with_retries(
                        context,
                        page,
                        url,
                        endpoint,
                        value,
                        out_dir,
                        profile,
                    )
        except Exception as exc:  # noqa: BLE001
            write_diagnostics(out_dir, page, exc)
        finally:
            context.close()
            browser.close()

    build_catalog(out_dir, include_by_pk=True)


def _collect_candidate_values(
    index_path: Path, out_dir: Path, fields: list[str]
) -> list[str]:
    values: set[str] = set()
    for record in _iter_index(index_path):
        payload_file = record.get("payload_file")
        if not payload_file or not payload_file.endswith(".json"):
            continue
        path = out_dir / payload_file
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        for field in fields:
            for value in _extract_values(payload, field):
                values.add(str(value))
    return sorted(values)[:50]


def _extract_values(payload: Any, field: str) -> Iterable[Any]:
    if isinstance(payload, dict):
        if field in payload and _is_scalar(payload[field]):
            yield payload[field]
        for value in payload.values():
            yield from _extract_values(value, field)
    elif isinstance(payload, list):
        for item in payload:
            yield from _extract_values(item, field)


def _is_scalar(value: Any) -> bool:
    return isinstance(value, (str, int))


def _load_endpoints(out_dir: Path) -> list[dict[str, Any]]:
    endpoints_path = out_dir / "catalog" / "endpoints.json"
    if endpoints_path.exists():
        data = read_json(endpoints_path)
        return data.get("endpoints", [])
    raw_index = out_dir / "raw" / "index.jsonl"
    endpoints: dict[tuple[str, str], dict[str, Any]] = {}
    for record in _iter_index(raw_index):
        method = str(record.get("method", "GET"))
        normalized = str(record.get("normalized_path", ""))
        key = (method, normalized)
        if key not in endpoints:
            endpoints[key] = {
                "method": method,
                "normalized_path": normalized,
            }
    return list(endpoints.values())


def _iter_index(index_path: Path) -> Iterable[dict[str, Any]]:
    if not index_path.exists():
        return
    with index_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def _build_url(origin: str, endpoint: dict[str, Any], value: str) -> str | None:
    path = endpoint.get("normalized_path")
    if not path:
        return None
    if "{id}" in path:
        path = path.replace("{id}", value)
    if "{uuid}" in path:
        path = path.replace("{uuid}", value)
    return f"{origin}{path}"


def _rate_limit(last_request_time: list[float]) -> None:
    now = time.monotonic()
    elapsed = now - last_request_time[0]
    if elapsed < 0.5:
        time.sleep(0.5 - elapsed)
    last_request_time[0] = time.monotonic()


def _fetch_with_retries(
    context: Any,
    page: Any,
    url: str,
    endpoint: dict[str, Any],
    value: str,
    out_dir: Path,
    profile: ProfileConfig,
) -> None:
    attempts = 0
    while attempts < 3:
        attempts += 1
        try:
            response = context.request.get(url)
            body = response.body()
            content_type = response.headers.get("content-type")
            json_candidate = detect_json_bytes(body, content_type)
            if not json_candidate.parsed_ok:
                return
            relative_dir = (
                Path("by_pk") / safe_filename(endpoint["normalized_path"].strip("/"))
            )
            output_path = out_dir / relative_dir
            output_path.mkdir(parents=True, exist_ok=True)
            file_name = safe_filename(value) + ".json"
            full_path = output_path / file_name
            full_path.write_text(stable_json_dumps(json_candidate.parsed), encoding="utf-8")

            index_record = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "page_url": _best_effort_page_url(response, page),
                "method": "GET",
                "url": url,
                "normalized_path": endpoint.get("normalized_path"),
                "status": response.status,
                "request_headers": {},
                "response_headers": redact_headers(
                    response.headers, profile.redaction.header_names
                ),
                "payload_file": str(relative_dir / file_name),
                "parsed_ok": True,
                "body_size_bytes": len(body),
            }
            append_jsonl(out_dir / "by_pk" / "index.jsonl", index_record)
            return
        except Exception:  # noqa: BLE001
            time.sleep(0.5 * attempts)
            continue
