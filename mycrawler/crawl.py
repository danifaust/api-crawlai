from __future__ import annotations

import re
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

from .capture import CaptureContext
from .config import ProfileConfig
from .diagnostics import write_diagnostics
from .login_replay import perform_login
from .storage import append_jsonl, read_json, write_json
from .utils import is_same_origin, normalize_url, setup_logging


def crawl_site(
    profile_path: Path,
    username: str,
    password: str,
    out_dir: Path,
    verbose: bool,
) -> None:
    logger = setup_logging(verbose)
    profile_data = read_json(profile_path)
    profile = ProfileConfig.from_dict(profile_data)
    out_dir.mkdir(parents=True, exist_ok=True)
    homepage = profile.site.get("homepage")
    if not homepage:
        raise ValueError("Profile is missing site.homepage")

    include_re = re.compile(profile.crawl.include_regex) if profile.crawl.include_regex else None
    exclude_re = re.compile(profile.crawl.exclude_regex) if profile.crawl.exclude_regex else None

    ensure_pages_path = out_dir / "raw" / "pages.jsonl"

    pages_visited = 0
    errors: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        capture = CaptureContext(
            out_dir=out_dir,
            origin=profile.site.get("origin", ""),
            api_capture=profile.api_capture,
            redaction=profile.redaction,
            logger=logger,
        )
        capture.attach(page)

        try:
            page.goto(homepage, wait_until="domcontentloaded")
            perform_login(page, profile_data, username, password, verbose)
            queue = deque([(normalize_url(page.url), 0)])
            visited: set[str] = set()

            while queue and pages_visited < profile.crawl.max_pages:
                url, depth = queue.popleft()
                if url in visited:
                    continue
                if depth > profile.crawl.max_depth:
                    continue

                visited.add(url)
                try:
                    page.goto(url, wait_until="domcontentloaded")
                    page.wait_for_load_state("networkidle", timeout=10000)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{url}: {type(exc).__name__}")
                    write_diagnostics(out_dir, page, exc)
                    continue

                pages_visited += 1
                append_jsonl(
                    ensure_pages_path,
                    {"url": url, "depth": depth},
                )

                if depth >= profile.crawl.max_depth:
                    continue

                links = _extract_links(page)
                filtered = _filter_links(
                    links,
                    origin=profile.site.get("origin", ""),
                    same_origin=profile.crawl.same_origin,
                    include_re=include_re,
                    exclude_re=exclude_re,
                )

                for link in filtered:
                    if link not in visited:
                        queue.append((link, depth + 1))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"crawl: {type(exc).__name__}")
            write_diagnostics(out_dir, page, exc)
        finally:
            context.close()
            browser.close()

    write_json(
        out_dir / "raw" / "crawl_stats.json",
        {"pages_visited": pages_visited, "errors": errors},
    )


def _extract_links(page: Any) -> list[str]:
    try:
        links = page.evaluate(
            "Array.from(document.querySelectorAll('a[href]')).map(a => a.href)"
        )
        if not isinstance(links, list):
            return []
        normalized = sorted({normalize_url(link) for link in links if link})
        return normalized
    except Exception:
        return []


def _filter_links(
    links: list[str],
    origin: str,
    same_origin: bool,
    include_re: re.Pattern[str] | None,
    exclude_re: re.Pattern[str] | None,
) -> list[str]:
    filtered: list[str] = []
    for link in links:
        url = link
        if same_origin and origin and not is_same_origin(url, origin):
            continue
        if include_re and not include_re.search(url):
            continue
        if exclude_re and exclude_re.search(url):
            continue
        filtered.append(url)
    return filtered
