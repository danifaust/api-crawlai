from __future__ import annotations

from typing import Any

from playwright.sync_api import Page

from .utils import setup_logging


class SelectorNotFoundError(RuntimeError):
    pass


def perform_login(
    page: Page, profile: dict[str, Any], username: str, password: str, verbose: bool
) -> None:
    logger = setup_logging(verbose)
    steps = profile.get("login", {}).get("steps", [])
    for step in steps:
        action = step.get("action")
        if action == "fill":
            selector = _resolve_selector(page, step)
            value_from = step.get("value_from")
            if value_from == "username":
                page.fill(selector, username)
            elif value_from == "password":
                page.fill(selector, password)
            else:
                raise ValueError("Unknown value_from in login step")
        elif action == "click":
            selector = _resolve_selector(page, step)
            page.click(selector)
        elif action == "wait":
            wait_until = step.get("wait_until", "networkidle")
            timeout_ms = int(step.get("timeout_ms", 30000))
            page.wait_for_load_state(wait_until, timeout=timeout_ms)
        else:
            logger.warning(
                "Unknown login action",
                extra={"extra": {"action": action}},
            )


def _resolve_selector(page: Page, step: dict[str, Any]) -> str:
    selectors = [step.get("selector")] + list(step.get("fallbacks", []))
    for selector in selectors:
        if not selector:
            continue
        if page.query_selector(selector):
            return selector
    raise SelectorNotFoundError("Login selector not found")
