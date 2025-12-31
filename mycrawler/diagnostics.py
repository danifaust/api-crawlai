from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from playwright.sync_api import Page

from .utils import ensure_directory, sanitize_html


def write_diagnostics(out_dir: Path, page: Page | None, exc: Exception) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    diag_dir = out_dir / "diagnostics" / stamp
    ensure_directory(diag_dir)

    error_payload = {
        "type": type(exc).__name__,
        "message": str(exc),
        "stack": traceback.format_exc(),
    }
    (diag_dir / "error.json").write_text(
        json.dumps(error_payload, sort_keys=True, indent=2),
        encoding="utf-8",
    )

    if page is not None:
        try:
            page.screenshot(path=str(diag_dir / "screenshot.png"), full_page=True)
        except Exception:
            pass
        try:
            html = page.content()
            (diag_dir / "page.html").write_text(
                sanitize_html(html), encoding="utf-8"
            )
        except Exception:
            pass

    return diag_dir
