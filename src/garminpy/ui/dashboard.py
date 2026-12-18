"""Render a garminpy bundle (schema_version 1) into one self-contained offline HTML file."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from garminpy.store import atomic_write_text

_DATA_MARK = "/*__GARMINPY_BUNDLE__*/"
_CSS_MARK = "/*__GARMINPY_CSS__*/"
_GLOSSARY_MARK = "/*__GARMINPY_GLOSSARY__*/"
_BENCHMARKS_MARK = "/*__GARMINPY_BENCHMARKS__*/"
_LIB_JS_MARK = "/*__GARMINPY_LIB_JS__*/"
_VIEWS_JS_MARK = "/*__GARMINPY_VIEWS_JS__*/"


def _read_asset(name: str) -> str:
    return resources.files("garminpy.ui").joinpath(name).read_text(encoding="utf-8")


def _read_json_asset(name: str, default):
    data = json.loads(_read_asset(name))
    return data if isinstance(data, type(default)) else default


def _embed_json(bundle: object) -> str:
    """JSON safe to place inside <script type="application/json"> or inline JS.

    Every '<', '>' and '&' is \\u-escaped (valid JSON, so JSON.parse round-trips),
    which makes '</script>' and '<!--' impossible. ensure_ascii also escapes U+2028/9.
    """
    s = json.dumps(bundle, ensure_ascii=True, separators=(",", ":"), default=str)
    return s.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_dashboard(bundle: dict) -> str:
    """Compose modular UI assets and bundle data into one self-contained HTML string."""
    html = _read_asset("template.html")
    if _DATA_MARK not in html:
        raise RuntimeError("template.html is missing the data placeholder")
    replacements = (
        (_CSS_MARK, _read_asset("styles.css")),
        (_DATA_MARK, _embed_json(bundle or {})),
        (_GLOSSARY_MARK, _embed_json(_read_json_asset("glossary.json", []))),
        (_BENCHMARKS_MARK, _embed_json(_read_json_asset("benchmarks.json", {}))),
        (_LIB_JS_MARK, _read_asset("lib.js")),
        (_VIEWS_JS_MARK, _read_asset("views.js")),
    )
    for mark, value in replacements:
        if mark in html:
            html = html.replace(mark, value, 1)
    return html


def build_dashboard_file(bundle: dict, out_path, *, force: bool = False) -> Path:
    out = Path(out_path)
    if out.exists() and not force:
        raise FileExistsError(
            f"Dashboard file already exists at {out}. "
            "Ask the user for confirmation before overwriting, or pass force=True / --force."
        )
    atomic_write_text(out, build_dashboard(bundle))
    return out
