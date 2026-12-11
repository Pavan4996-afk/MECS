from __future__ import annotations

from pathlib import Path


def load_stylesheet() -> str:
    base = Path(__file__).parent
    css = (base / "theme.qss").read_text(encoding="utf-8")
    return css.replace("@ASSETS@", (base / "assets").as_posix())
