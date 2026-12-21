"""Where files are. The app's own files (shapes, icon) come with it and are only read. Your presets and
shapes are in a folder of yours, outside the app, so a new version of the app leaves them alone:

    ~/Library/Application Support/Blur Sharpen/presets and /shapes   (on a Mac)

To keep them somewhere else, set BLUR_SHARPEN_FOLDER before starting the app. The tests do.
"""
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QStandardPaths, QUrl
from PyQt6.QtGui import QDesktopServices

# The packaged app (made by packaging/build_mac.py) keeps its own files inside Blur Sharpen.app
APP_DIR = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
BUILT_IN_SHAPES = APP_DIR / "shapes"
ICON = APP_DIR / "assets" / "icon_1024.png"
GUIDE = APP_DIR / "docs" / "guide.md"   # its pictures are beside it, in guide/


def _standard(kind):
    return Path(QStandardPaths.writableLocation(kind) or Path.home())


USER_DIR = Path(os.environ.get("BLUR_SHARPEN_FOLDER")
                or _standard(QStandardPaths.StandardLocation.GenericDataLocation) / "Blur Sharpen")
PRESET_DIR = USER_DIR / "presets"
SHAPES_DIR = USER_DIR / "shapes"
SAVE_DIR = _standard(QStandardPaths.StandardLocation.PicturesLocation)   # until the first save


def shape_name(path):
    """A shape's name in the menu, from its file: rounded_triangle.svg is "Rounded triangle"."""
    n = Path(path).stem.replace("_", " ").strip()
    return n[:1].upper() + n[1:]


def shape_files():
    """Every SVG and PNG for the Shape menu: the app's own and yours. One of yours with the same name
    as one of the app's takes its place."""
    def files(folder):
        return [p for p in folder.iterdir() if p.suffix.lower() in (".svg", ".png")
                and not p.name.startswith(".")] if folder.is_dir() else []
    mine = files(SHAPES_DIR)
    names = {shape_name(p).lower() for p in mine}
    return sorted(mine + [p for p in files(BUILT_IN_SHAPES) if shape_name(p).lower() not in names],
                  key=lambda p: p.name.lower())


def show_folder(folder):
    """Open a folder in the Finder. The folders for presets and shapes are made if they aren't there yet."""
    for f in (PRESET_DIR, SHAPES_DIR):
        f.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
