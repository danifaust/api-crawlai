from pathlib import Path

from mycrawler.catalog import build_catalog
from mycrawler.storage import append_jsonl, write_json


def test_catalog_aggregation(tmp_path: Path) -> None:
    raw_payloads = tmp_path / "raw" / "payloads"
    raw_payloads.mkdir(parents=True, exist_ok=True)

    payload1 = {"id": 1, "name": "one", "nested": {"value": 10}}
    payload2 = {"id": 2, "name": "two", "nested": {"value": 20, "extra": 1}}

    write_json(raw_payloads / "a.json", payload1)
    write_json(raw_payloads / "b.json", payload2)

    record1 = {
        "method": "GET",
        "url": "https://example.local/api/items/1",
        "normalized_path": "/api/items/{id}",
        "status": 200,
        "payload_file": "raw/payloads/a.json",
    }
    record2 = {
        "method": "GET",
        "url": "https://example.local/api/items/2",
        "normalized_path": "/api/items/{id}",
        "status": 200,
        "payload_file": "raw/payloads/b.json",
    }

    append_jsonl(tmp_path / "raw" / "index.jsonl", record1)
    append_jsonl(tmp_path / "raw" / "index.jsonl", record2)

    build_catalog(tmp_path)

    endpoints = (tmp_path / "catalog" / "endpoints.json").read_text(encoding="utf-8")
    models = (tmp_path / "catalog" / "models.json").read_text(encoding="utf-8")
    keys = (tmp_path / "catalog" / "keys.json").read_text(encoding="utf-8")

    assert "/api/items/{id}" in endpoints
    assert "nested.value" in models
    assert "id" in keys
