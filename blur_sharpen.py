"""Start Blur Sharpen:  python3 blur_sharpen.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from blur_sharpen_app import main

if __name__ == "__main__":
    main()
