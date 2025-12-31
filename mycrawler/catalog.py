from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from .storage import iter_jsonl, read_json, write_json
from .utils import normalize_path


def build_catalog(out_dir: Path, include_by_pk: bool = False) -> None:
    raw_index = out_dir / "raw" / "index.jsonl"
    records = list(iter_jsonl(raw_index))
    if include_by_pk:
        by_pk_index = out_dir / "by_pk" / "index.jsonl"
        records.extend(iter_jsonl(by_pk_index))

    endpoints = _aggregate_endpoints(records)
    models = _infer_models(records, out_dir)
    keys = _infer_keys(records, out_dir)

    write_json(out_dir / "catalog" / "endpoints.json", endpoints)
    write_json(out_dir / "catalog" / "models.json", models)
    write_json(out_dir / "catalog" / "keys.json", keys)


def _aggregate_endpoints(records: Iterable[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for record in records:
        method = str(record.get("method", "GET"))
        normalized = str(
            record.get("normalized_path") or normalize_path(record.get("url", ""))
        )
        key = (method, normalized)
        if key not in groups:
            groups[key] = {
                "method": method,
                "normalized_path": normalized,
                "count": 0,
                "status_histogram": defaultdict(int),
                "example_urls": set(),
                "sample_payload_files": set(),
            }
        group = groups[key]
        group["count"] += 1
        status = record.get("status")
        if status is not None:
            group["status_histogram"][int(status)] += 1
        url = record.get("url")
        if url:
            group["example_urls"].add(url)
        payload_file = record.get("payload_file")
        if payload_file:
            group["sample_payload_files"].add(payload_file)

    output: list[dict[str, Any]] = []
    for key in sorted(groups.keys()):
        group = groups[key]
        output.append(
            {
                "method": group["method"],
                "normalized_path": group["normalized_path"],
                "count": group["count"],
                "status_histogram": _sorted_histogram(group["status_histogram"]),
                "example_urls": sorted(group["example_urls"])[:5],
                "sample_payload_files": sorted(group["sample_payload_files"])[:3],
            }
        )
    return {"endpoints": output}


def _sorted_histogram(histogram: dict[int, int]) -> dict[str, int]:
    return {str(status): histogram[status] for status in sorted(histogram)}


def _infer_models(records: Iterable[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    payloads_by_endpoint: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for record in records:
        payload_file = record.get("payload_file")
        if not payload_file:
            continue
        path = out_dir / payload_file
        if not path.exists() or not path.suffix == ".json":
            continue
        try:
            payload = read_json(path)
        except json.JSONDecodeError:
            continue
        method = str(record.get("method", "GET"))
        normalized = str(record.get("normalized_path"))
        payloads_by_endpoint[(method, normalized)].append(payload)

    models: list[dict[str, Any]] = []
    for key in sorted(payloads_by_endpoint.keys()):
        method, normalized = key
        payloads = payloads_by_endpoint[key]
        model = _infer_model_for_payloads(payloads)
        models.append({"method": method, "normalized_path": normalized, **model})
    return {"models": models}


def _infer_model_for_payloads(payloads: list[Any]) -> dict[str, Any]:
    kinds = {_kind(payload) for payload in payloads}
    if len(kinds) == 1:
        kind = next(iter(kinds))
    else:
        kind = "unknown"

    fields = []
    if kind in {"object", "list"}:
        field_counts: dict[str, int] = defaultdict(int)
        total = 0
        for payload in payloads:
            for obj in _iter_objects(payload):
                total += 1
                for field in _collect_fields(obj, max_depth=2):
                    field_counts[field] += 1
        fields = _sorted_fields(field_counts, total)
    return {"kind": kind, "fields": fields}


def _kind(payload: Any) -> str:
    if isinstance(payload, dict):
        return "object"
    if isinstance(payload, list):
        return "list"
    if payload is None:
        return "unknown"
    return "scalar"


def _iter_objects(payload: Any) -> Iterable[dict[str, Any]]:
    if isinstance(payload, dict):
        yield payload
    elif isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                yield item


def _collect_fields(payload: dict[str, Any], max_depth: int) -> Iterable[str]:
    stack = [(payload, "", 0)]
    while stack:
        current, prefix, depth = stack.pop()
        for key, value in current.items():
            name = f"{prefix}{key}" if prefix else key
            yield name
            if depth + 1 >= max_depth:
                continue
            if isinstance(value, dict):
                stack.append((value, f"{name}.", depth + 1))
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        stack.append((item, f"{name}.", depth + 1))
                        break


def _sorted_fields(field_counts: dict[str, int], total: int) -> list[dict[str, Any]]:
    items = []
    for field, count in field_counts.items():
        frequency = round(count / total, 4) if total else 0
        items.append({"name": field, "count": count, "frequency": frequency})
    items.sort(key=lambda item: (-item["count"], item["name"]))
    return items


def _infer_keys(records: Iterable[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    key_stats: dict[str, dict[str, Any]] = {}
    for record in records:
        payload_file = record.get("payload_file")
        if not payload_file:
            continue
        path = out_dir / payload_file
        if not path.exists() or path.suffix != ".json":
            continue
        try:
            payload = read_json(path)
        except json.JSONDecodeError:
            continue
        endpoint_label = f"{record.get('method', 'GET')} {record.get('normalized_path')}"
        for obj in _iter_objects(payload):
            for field, value in obj.items():
                if not _is_key_candidate(field, value):
                    continue
                if field not in key_stats:
                    key_stats[field] = {
                        "field": field,
                        "count": 0,
                        "endpoints": set(),
                        "score": _key_score(field, value),
                    }
                key_stats[field]["count"] += 1
                key_stats[field]["endpoints"].add(endpoint_label)

    keys = list(key_stats.values())
    for item in keys:
        item["endpoints"] = sorted(item["endpoints"])
    keys.sort(key=lambda item: (-item["score"], -item["count"], item["field"]))
    return {"keys": keys}


def _is_key_candidate(field: str, value: Any) -> bool:
    field_lower = field.lower()
    if field_lower in {"id", "facility_id"}:
        return True
    if field_lower.endswith("_id"):
        return True
    if field_lower.endswith("id"):
        return True
    if "uuid" in field_lower or "guid" in field_lower:
        return True
    if isinstance(value, str) and _looks_like_uuid(value):
        return True
    return False


def _looks_like_uuid(value: str) -> bool:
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


def _key_score(field: str, value: Any) -> int:
    field_lower = field.lower()
    if field_lower in {"id", "facility_id"}:
        return 100
    if field_lower.endswith("_id"):
        return 90
    if field_lower.endswith("id"):
        return 80
    if "uuid" in field_lower or "guid" in field_lower:
        return 70
    if isinstance(value, str) and _looks_like_uuid(value):
        return 65
    return 10
