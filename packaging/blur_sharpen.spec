# PyInstaller recipe for the Mac app. Don't run it by itself: python3 packaging/build_mac.py does that.
# The app's own files go inside Blur Sharpen.app; src/folders.py finds them there.
from pathlib import Path

ROOT = Path(SPECPATH).parent
VERSION = (ROOT / "src" / "version.py").read_text().split('"')[-2]

a = Analysis(
    [str(ROOT / "blur_sharpen.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "shapes"), "shapes"),
           (str(ROOT / "assets" / "icon_1024.png"), "assets"),
           (str(ROOT / "docs" / "guide.md"), "docs"),
           (str(ROOT / "docs" / "guide"), "docs/guide"),
           (str(ROOT / "LICENSE"), ".")],
    # scipy.special._cdflib: new in SciPy 1.13, missed by the PyInstaller hooks of early 2024
    hiddenimports=["package_check", "PyQt6.QtSvg", "scipy.special._cdflib"],
    # Libraries on this Mac that other libraries can use but the app never does (PyTorch alone is 276 MB)
    excludes=["torch", "torchaudio", "torchvision", "Cython", "google", "lxml", "markupsafe", "jinja2",
              "psutil", "yaml", "sympy", "numba", "dask", "pandas", "matplotlib", "IPython", "pytest",
              "tkinter", "PyQt5", "PySide6", "PySide2"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Blur Sharpen", console=False,
          target_arch="arm64", argv_emulation=False, codesign_identity=None)
coll = COLLECT(exe, a.binaries, a.datas, name="Blur Sharpen")
app = BUNDLE(
    coll, name="Blur Sharpen.app", icon=str(ROOT / "assets" / "BlurSharpen.icns"),
    bundle_identifier="com.joelertola.blursharpen", version=VERSION,
    info_plist={
        "CFBundleDisplayName": "Blur Sharpen",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",   # Qt, SciPy and scikit-image are built for macOS 12 and later
        "LSArchitecturePriority": ["arm64"],
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "Copyright 2026 Joe Lertola. GNU General Public License, version 3.",
    },
)
