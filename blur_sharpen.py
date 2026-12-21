"""Start Blur Sharpen:  python3 blur_sharpen.py      Check it without the window:  python3 blur_sharpen.py --check"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from blur_sharpen_app import main

if __name__ == "__main__":
    if "--check" in sys.argv:   # test the app's files and libraries without the window
        from package_check import check
        sys.exit(check())
    main()
