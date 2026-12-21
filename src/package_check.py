"""python3 blur_sharpen.py --check, or for the packaged app: "Blur Sharpen.app/Contents/MacOS/Blur Sharpen" --check

Checks, without showing the window, that the app's own files and every library it needs are there and work:
the shapes, icon and user guide, the photo formats, every built-in preset (a few steps on a made-up photo),
and the window itself, made off screen. Prints a line for each and returns 0 if all pass. Your presets,
shapes and preferences are not touched. Used to test a package before it is shared.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path


def check():
    tmp = Path(tempfile.mkdtemp(prefix="blur_sharpen_check_"))
    os.environ["BLUR_SHARPEN_FOLDER"] = str(tmp / "user")   # not your presets and shapes
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    failed = []

    def say(what, good, detail=""):
        print(("ok    " if good else "FAIL  ") + what + (f": {detail}" if detail else ""), flush=True)
        if not good:
            failed.append(what)

    try:
        import numpy as np
        from PIL import Image
        from PyQt6.QtCore import QSettings
        from PyQt6.QtGui import QImageReader
        from PyQt6.QtWidgets import QApplication

        import folders
        from version import VERSION
        app = QApplication.instance() or QApplication([sys.argv[0]])
        print(f"Blur Sharpen {VERSION}{', packaged' if getattr(sys, 'frozen', False) else ''}: "
              f"its own files are in {folders.APP_DIR}", flush=True)

        shapes = sorted(p.name for p in folders.BUILT_IN_SHAPES.glob("*.svg"))
        say("the app's shapes", len(shapes) >= 3, ", ".join(shapes))
        say("the icon", folders.ICON.exists())
        pictures = list((folders.GUIDE.parent / "guide").glob("*.webp"))
        say("the user guide", folders.GUIDE.exists() and len(pictures) >= 14, f"{len(pictures)} pictures")
        formats = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}
        need = {"jpeg", "png", "tiff", "webp", "heic"}
        say("photo formats", need <= formats, "missing " + ", ".join(sorted(need - formats)) if need - formats
            else ", ".join(sorted(need)))

        from engine import load_shape
        sizes = [load_shape(str(folders.BUILT_IN_SHAPES / s), (64, 64)).mean() for s in shapes]
        say("shapes drawn from SVG", all(0.05 < m < 0.95 for m in sizes))

        # a made-up photo: soft light and dark areas
        y, x = np.mgrid[0:96, 0:96]
        photo = tmp / "photo.png"
        Image.fromarray((127 + 100 * np.sin(x / 9) * np.cos(y / 13)).astype(np.uint8)).save(photo)
        import headless
        from presets import BUILT_IN
        bad = []
        for name, recipe in BUILT_IN.items():
            for color in (False, True) if name == next(iter(BUILT_IN)) else (False,):
                try:
                    s = headless.settings(recipe, name, 64, 64, steps=2, color=color, photo=str(photo))
                    out = headless.render(s).output()
                    if not np.isfinite(out).all():
                        bad.append(name)
                except Exception as e:   # noqa: BLE001 (report every failure, keep going)
                    bad.append(f"{name} ({e})")
        say(f"all {len(BUILT_IN)} built-in presets run", not bad, "; ".join(bad))

        import blur_sharpen_app as A
        A.QSettings = lambda *a: QSettings("JoeLertola", "BlurSharpenCheck")   # not your preferences
        w = A.MainWindow()
        w.show()
        app.processEvents()
        say("the window", w.isVisible())
        w.close()
        QSettings("JoeLertola", "BlurSharpenCheck").clear()
    except Exception as e:   # noqa: BLE001
        import traceback
        traceback.print_exc()
        say("the check itself", False, str(e))
    finally:
        shutil.rmtree(tmp, True)
    print("ALL PASS" if not failed else "FAILED: " + ", ".join(failed), flush=True)
    return 1 if failed else 0
