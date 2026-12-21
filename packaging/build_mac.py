"""Make the Mac download: dist/Blur Sharpen.app and dist/BlurSharpen-<version>.dmg.

Run from anywhere:  python3 packaging/build_mac.py   (about two minutes; needs: pip3 install pyinstaller)

It builds the app with PyInstaller for Apple silicon (blur_sharpen.spec), runs the app's own check on the
built app (blur_sharpen.py --check, off screen), and only then makes the disk image: the app, a shortcut to
Applications, and "How to open Blur Sharpen.txt". The app is not signed by Apple, so a Mac asks before
opening it the first time; the text file says what to do.
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST, BUILD = ROOT / "dist", ROOT / "build"
VERSION = (ROOT / "src" / "version.py").read_text().split('"')[-2]
APP = DIST / "Blur Sharpen.app"
DMG = DIST / f"BlurSharpen-{VERSION}.dmg"

HOW_TO_OPEN = f"""Blur Sharpen {VERSION}, for Macs with Apple silicon (M1 or later), macOS 12 or later.

1. Drag Blur Sharpen to the Applications folder.
2. Double-click it. The first time, the Mac says it can't check the app for malware, because
   Blur Sharpen isn't signed by Apple. Click Done.
3. Open System Settings, Privacy & Security. Near the bottom it says "Blur Sharpen" was blocked.
   Click Open Anyway, then Open Anyway again, and enter your Mac's password.

After that it opens like any other app.

The user guide is in the Help menu. Pictures made with it: https://blursharpen.joelertola.com
Free to use, change and share under the GNU General Public License, version 3.
"""


def run(cmd, **kw):
    print("$", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def main():
    shutil.rmtree(DIST, True)
    shutil.rmtree(BUILD, True)
    run(["/usr/bin/arch", "-arm64", sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "--distpath", DIST, "--workpath", BUILD, HERE / "blur_sharpen.spec"])
    shutil.rmtree(DIST / "Blur Sharpen", True)   # the loose copy; the .app holds the same files

    print("\nChecking the built app, off screen:", flush=True)
    r = subprocess.run([APP / "Contents" / "MacOS" / "Blur Sharpen", "--check"], capture_output=True, text=True,
                       env={"QT_QPA_PLATFORM": "offscreen", "HOME": str(Path.home()), "PATH": "/usr/bin:/bin"})
    print(r.stdout)
    if r.returncode:
        print(r.stderr[-3000:])
        sys.exit("The built app failed its check; no disk image made.")

    stage = BUILD / "dmg"
    shutil.rmtree(stage, True)
    stage.mkdir(parents=True)
    run(["ditto", APP, stage / APP.name])   # ditto keeps the app's links and signatures
    (stage / "Applications").symlink_to("/Applications")
    (stage / "How to open Blur Sharpen.txt").write_text(HOW_TO_OPEN)
    run(["hdiutil", "create", "-volname", f"Blur Sharpen {VERSION}", "-srcfolder", stage, "-ov",
         "-format", "UDZO", DMG])
    size = lambda p: sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())
    print(f"\nMade {APP.relative_to(ROOT)} ({size(APP) / 1e6:.0f} MB) and {DMG.relative_to(ROOT)} "
          f"({DMG.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
