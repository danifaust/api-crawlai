from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import Page, sync_playwright

from .storage import write_json
from .utils import setup_logging

SELECTOR_CAPTURE_SCRIPT = """
(() => {
  if (window.__selectorCapture) {
    return;
  }

  function cssEscape(value) {
    if (window.CSS && CSS.escape) {
      return CSS.escape(value);
    }
    return value.replace(/[^a-zA-Z0-9_-]/g, "\\$");
  }

  function attrSelector(el, attr) {
    const value = el.getAttribute(attr);
    if (!value) {
      return null;
    }
    return `[${attr}="${cssEscape(value)}"]`;
  }

  function inputNameSelector(el) {
    if (el.tagName && el.tagName.toLowerCase() === "input") {
      const name = el.getAttribute("name");
      if (name) {
        return `input[name="${cssEscape(name)}"]`;
      }
    }
    return null;
  }

  function ariaLabelSelector(el) {
    const label = el.getAttribute("aria-label");
    if (!label) {
      return null;
    }
    return `[aria-label="${cssEscape(label)}"]`;
  }

  function shortCssPath(el) {
    const segments = [];
    let current = el;
    let safety = 0;
    while (current && current !== document.body && safety < 6) {
      if (current.tagName && current.tagName.toLowerCase() === "form") {
        break;
      }
      const tag = current.tagName ? current.tagName.toLowerCase() : "div";
      let index = 1;
      if (current.parentElement) {
        const siblings = Array.from(current.parentElement.children).filter(
          (sibling) => sibling.tagName === current.tagName
        );
        index = siblings.indexOf(current) + 1;
      }
      segments.unshift(`${tag}:nth-of-type(${index})`);
      current = current.parentElement;
      safety += 1;
    }
    const anchor = current && current.tagName
      ? current.tagName.toLowerCase()
      : "body";
    if (segments.length === 0) {
      return anchor;
    }
    return `${anchor} > ${segments.join(" > ")}`;
  }

  function computeSelectors(el) {
    const candidates = [];
    const dataAttrs = ["data-testid", "data-test", "data-qa"];
    for (const attr of dataAttrs) {
      const selector = attrSelector(el, attr);
      if (selector) {
        candidates.push(selector);
        break;
      }
    }
    if (el.id) {
      candidates.push(`#${cssEscape(el.id)}`);
    }
    const inputSel = inputNameSelector(el);
    if (inputSel) {
      candidates.push(inputSel);
    }
    const ariaSel = ariaLabelSelector(el);
    if (ariaSel) {
      candidates.push(ariaSel);
    }
    candidates.push(shortCssPath(el));

    const unique = [];
    for (const candidate of candidates) {
      if (candidate && !unique.includes(candidate)) {
        unique.push(candidate);
      }
    }
    return unique;
  }

  window.__selectorCapture = [];
  document.addEventListener(
    "click",
    (event) => {
      const target = event.target;
      if (!target || window.__selectorCapture.length >= 3) {
        return;
      }
      const selectors = computeSelectors(target);
      if (selectors.length > 0) {
        window.__selectorCapture.push({
          primary: selectors[0],
          fallbacks: selectors.slice(1)
        });
      }
    },
    true
  );
})();
"""


def create_profile(homepage: str, out_path: Path, verbose: bool) -> None:
    logger = setup_logging(verbose)
    parsed = urlparse(homepage)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    logger.info(
        "Starting guided profile creation",
        extra={"extra": {"homepage": homepage}},
    )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.add_init_script(SELECTOR_CAPTURE_SCRIPT)
        page.goto(homepage, wait_until="domcontentloaded")
        _wait_for_selector_capture(page)
        capture = page.evaluate("window.__selectorCapture")
        context.close()
        browser.close()

    profile = build_profile_from_capture(homepage, origin, capture)
    write_json(out_path, profile)
    logger.info(
        "Profile created",
        extra={"extra": {"profile_path": str(out_path)}},
    )


def _wait_for_selector_capture(page: Page) -> None:
    page.wait_for_function(
        "window.__selectorCapture && window.__selectorCapture.length >= 3",
        timeout=0,
    )


def build_profile_from_capture(
    homepage: str, origin: str, capture: list[dict[str, Any]]
) -> dict[str, Any]:
    if len(capture) < 3:
        raise ValueError("Expected three selector captures")

    def selector_block(item: dict[str, Any]) -> dict[str, Any]:
        fallbacks = [fb for fb in item.get("fallbacks", []) if fb]
        return {
            "primary": item.get("primary"),
            "fallbacks": fallbacks,
        }

    selectors = {
        "username": selector_block(capture[0]),
        "password": selector_block(capture[1]),
        "submit": selector_block(capture[2]),
    }

    login_steps = [
        {
            "action": "fill",
            "selector": selectors["username"]["primary"],
            "fallbacks": selectors["username"]["fallbacks"],
            "value_from": "username",
        },
        {
            "action": "fill",
            "selector": selectors["password"]["primary"],
            "fallbacks": selectors["password"]["fallbacks"],
            "value_from": "password",
        },
        {
            "action": "click",
            "selector": selectors["submit"]["primary"],
            "fallbacks": selectors["submit"]["fallbacks"],
        },
        {
            "action": "wait",
            "wait_until": "networkidle",
            "timeout_ms": 30000,
        },
    ]

    profile = {
        "version": "1.0",
        "site": {
            "homepage": homepage,
            "origin": origin,
        },
        "login": {
            "selectors": selectors,
            "steps": login_steps,
        },
        "success_heuristics": {
            "url_not_contains": ["login", "signin"],
            "selector_not_exists": ["css=input[type=password]"],
            "min_authed_api_200": 1,
        },
        "crawl": {
            "max_pages": 50,
            "max_depth": 3,
            "same_origin": True,
            "include_regex": None,
            "exclude_regex": None,
        },
        "api_capture": {
            "url_allow_regex": "/api/|/v1/|/v2/|/rest|/services",
            "same_origin": True,
            "save_non_json": False,
        },
        "redaction": {
            "header_names": [
                "authorization",
                "cookie",
                "set-cookie",
                "proxy-authorization",
                "x-api-key",
            ]
        },
    }
    return profile
