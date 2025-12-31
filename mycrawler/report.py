from __future__ import annotations

from pathlib import Path
from typing import Any

from .storage import iter_jsonl, read_json


def build_report(out_dir: Path) -> None:
    stats = _read_optional_json(out_dir / "raw" / "crawl_stats.json")
    endpoints = _read_optional_json(out_dir / "catalog" / "endpoints.json")
    models = _read_optional_json(out_dir / "catalog" / "models.json")
    keys = _read_optional_json(out_dir / "catalog" / "keys.json")

    total_pages = stats.get("pages_visited", 0)
    total_api = sum(1 for _ in iter_jsonl(out_dir / "raw" / "index.jsonl"))

    summary_lines = [
        "# Crawl Summary",
        "",
        f"- Total pages visited: {total_pages}",
        f"- Total API captures: {total_api}",
        "",
        "## Top endpoints by count",
    ]

    for entry in _top_endpoints(endpoints):
        summary_lines.append(
            f"- {entry['method']} {entry['normalized_path']}: {entry['count']}"
        )

    summary_lines.extend(["", "## Models discovered", ""])
    for model in models.get("models", []):
        fields = ", ".join(field["name"] for field in model.get("fields", [])[:5])
        summary_lines.append(
            f"- {model['method']} {model['normalized_path']} ({model['kind']}): {fields}"
        )

    summary_lines.extend(["", "## Key candidates", ""])
    for key in keys.get("keys", [])[:10]:
        summary_lines.append(
            f"- {key['field']} (score {key['score']}, count {key['count']})"
        )

    summary_lines.extend(["", "## Diagnostics", ""])
    diagnostics_dir = out_dir / "diagnostics"
    diagnostics = (
        sorted(p.name for p in diagnostics_dir.iterdir())
        if diagnostics_dir.exists()
        else []
    )
    errors = stats.get("errors", [])
    if errors:
        summary_lines.append("- Errors encountered:")
        for error in errors[:10]:
            summary_lines.append(f"  - {error}")
    if diagnostics:
        summary_lines.append("- Diagnostics bundles found:")
        for name in diagnostics:
            summary_lines.append(f"  - {name}")
    if not diagnostics and not errors:
        summary_lines.append("- No diagnostics bundles found")

    (out_dir / "reports").mkdir(parents=True, exist_ok=True)
    (out_dir / "reports" / "summary.md").write_text(
        "\n".join(summary_lines), encoding="utf-8"
    )


def _top_endpoints(endpoints: dict[str, Any]) -> list[dict[str, Any]]:
    items = endpoints.get("endpoints", [])
    items = sorted(
        items,
        key=lambda item: (-item["count"], item["method"], item["normalized_path"]),
    )
    return items[:10]


def _read_optional_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return read_json(path)
