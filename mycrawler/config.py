from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class CrawlSettings:
    max_pages: int
    max_depth: int
    same_origin: bool
    include_regex: str | None
    exclude_regex: str | None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CrawlSettings":
        return cls(
            max_pages=int(data.get("max_pages", 50)),
            max_depth=int(data.get("max_depth", 3)),
            same_origin=bool(data.get("same_origin", True)),
            include_regex=data.get("include_regex"),
            exclude_regex=data.get("exclude_regex"),
        )


@dataclass(frozen=True)
class ApiCaptureSettings:
    url_allow_regex: str
    same_origin: bool
    save_non_json: bool

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ApiCaptureSettings":
        return cls(
            url_allow_regex=str(
                data.get("url_allow_regex", "/api/|/v1/|/v2/|/rest|/services")
            ),
            same_origin=bool(data.get("same_origin", True)),
            save_non_json=bool(data.get("save_non_json", False)),
        )


@dataclass(frozen=True)
class RedactionSettings:
    header_names: list[str]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RedactionSettings":
        names = data.get("header_names") or []
        return cls(header_names=list(names))


@dataclass(frozen=True)
class ProfileConfig:
    version: str
    site: dict[str, Any]
    login: dict[str, Any]
    success_heuristics: dict[str, Any]
    crawl: CrawlSettings
    api_capture: ApiCaptureSettings
    redaction: RedactionSettings

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProfileConfig":
        return cls(
            version=str(data.get("version", "1.0")),
            site=dict(data.get("site", {})),
            login=dict(data.get("login", {})),
            success_heuristics=dict(data.get("success_heuristics", {})),
            crawl=CrawlSettings.from_dict(data.get("crawl", {})),
            api_capture=ApiCaptureSettings.from_dict(data.get("api_capture", {})),
            redaction=RedactionSettings.from_dict(data.get("redaction", {})),
        )
