from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QIcon  # pyright: ignore[reportMissingImports]


@lru_cache(maxsize=None)
def load_icon(icon_filename: str) -> QIcon:
    icon_path = Path(__file__).resolve().parent / "icons" / icon_filename
    return QIcon(str(icon_path))
